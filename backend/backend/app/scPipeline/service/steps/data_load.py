from __future__ import annotations

import gzip
import json
import shutil
from pathlib import Path
from typing import Any

from backend.app.scPipeline.service.common import ScPipelineRunnerError, StepRunResult


class ScanpyDataLoadStepMixin:
    def run_data_load(self, params: dict[str, Any]) -> StepRunResult:
        sc, pd = self._scanpy(), self._pandas()
        samples = self._selected_samples(params)
        if not samples:
            raise ScPipelineRunnerError('未找到可用样本，请至少启用一个有效的 CellRanger 样本')

        out_dir = self._step_dir('data_load')
        self._log(f'开始数据导入：启用 {len(samples)} 个样本')
        adatas = []
        sample_names = self._resolved_sample_names(params, samples)
        sample_groups = self._sample_groups(params)
        sample_rows = []
        platform = self._pipeline_platform()
        for sample in samples:
            source_name = self._sample_source_name(sample)
            if not source_name:
                raise ScPipelineRunnerError('CellRanger 样本缺少源文件夹名称')
            sample_name = sample_names.get(source_name, source_name)
            sample_group = sample_groups.get(source_name, sample_name)
            matrix_path = Path(sample.get('matrix_path') or sample.get('path') or '')
            if not matrix_path.exists():
                raise ScPipelineRunnerError(f'样本矩阵目录不存在: {matrix_path}')
            self._log(f'读取样本 {source_name}（分析名称：{sample_name}）: {matrix_path}')
            adata = self._read_sample_matrix(sc, pd, matrix_path, platform)
            adata.var_names_make_unique()
            adata.obs_names_make_unique()
            adata.obs[self.sample_obs_col] = sample_name
            adata.obs[self.group_obs_col] = sample_group
            adatas.append(adata)
            self._log(f'样本 {sample_name} 读取完成：{adata.n_obs} cells, {adata.n_vars} genes')
            sample_rows.append({
                '文件夹名称': source_name,
                '样本名称': sample_name,
                '样本分组': sample_group,
                '细胞数': int(adata.n_obs),
            })

        if len(adatas) == 1:
            merged = adatas[0]
        else:
            self._log('合并多样本 AnnData 对象')
            if hasattr(sc, 'concat'):
                merged = sc.concat(adatas, join='inner', index_unique=None, merge='same')
            else:
                merged = adatas[0].concatenate(*adatas[1:], index_unique=None)
                if 'batch' in merged.obs:
                    del merged.obs['batch']
        merged.obs_names_make_unique()
        merged.var_names_make_unique()

        merged.uns['qc_gene_sets_config_json'] = json.dumps(
            params.get('qc_gene_sets') or [],
            ensure_ascii=False,
        )

        pd.DataFrame(sample_rows).to_csv(out_dir / 'sample_groups.tsv', sep='\t', index=False)
        self._collect_cellranger_metadata(samples, out_dir, sample_names)
        metrics_table = None
        metrics_path = out_dir / 'metrics_summary.csv'
        if metrics_path.exists():
            metrics_table = pd.read_csv(metrics_path)
        self._log('数据导入完成，开始同步执行原始数据质控')
        qc_result = self._run_data_qc_analysis(merged, params)

        result_tables = {
            'samples': {
                'columns': ['文件夹名称', '样本名称', '样本分组', '细胞数'],
                'data': sample_rows,
            }
        }
        if metrics_table is not None:
            result_tables['metrics_summary'] = self._table(metrics_table)

        result_files = [self._file_item('sample_groups.tsv', '01-CellRanger/sample_groups.tsv')]
        if metrics_path.exists():
            result_files.append(self._file_item('metrics_summary.csv', '01-CellRanger/metrics_summary.csv', 'csv'))
        for sample in samples:
            source_name = self._sample_source_name(sample) or str(sample.get('sample') or '')
            sample_name = sample_names.get(source_name, source_name)
            if sample_name and (out_dir / sample_name / 'web_summary.html').exists():
                result_files.append(
                    self._file_item(f'{sample_name}/web_summary.html', f'01-CellRanger/{sample_name}/web_summary.html', 'html')
                )
        result_files.extend(qc_result.result_data.get('files', []))

        result_data = {
            'message': '数据导入和原始数据质控完成，已生成样本分组表和 02-Data_QC 质控结果。',
            'stats': {
                'total_cells': int(merged.n_obs),
                'total_genes': int(merged.n_vars),
                'sample_count': len(samples),
                'group_count': int(merged.obs[self.group_obs_col].nunique()),
                'median_genes': qc_result.result_data['stats']['median_genes'],
                'median_counts': qc_result.result_data['stats']['median_counts'],
                'median_mt_pct': qc_result.result_data['stats']['median_mt_pct'],
            },
            'tables': result_tables,
            'images': qc_result.result_data.get('images', {}),
            'files': result_files,
            'logs': self._logs('data_load'),
        }
        return StepRunResult(
            result_data=result_data,
            result_path=getattr(qc_result, 'result_path', None) or str(out_dir / 'sample_groups.tsv'),
        )

    def _pipeline_platform(self) -> str:
        metadata = self.pipeline.metadata_json or {}
        return str(metadata.get('tissue') or '').strip().lower()

    def _read_sample_matrix(self, sc, pd, matrix_path: Path, platform: str):
        if platform == 'c4':
            return self._read_c4_matrix(pd, matrix_path)
        feature_file = self._first_existing_matrix_file(
            matrix_path, 'features.tsv', required=False
        ) or self._first_existing_matrix_file(matrix_path, 'genes.tsv', required=False)
        if feature_file is not None and self._first_tsv_column_count(feature_file) == 2:
            self._log(f'检测到两列 10x 特征文件，按纯 Gene Expression 矩阵兼容读取: {feature_file}')
            return self._read_two_column_10x_matrix(sc, matrix_path, feature_file)
        standard_gzip = all((matrix_path / name).is_file() for name in ('matrix.mtx.gz', 'features.tsv.gz', 'barcodes.tsv.gz'))
        if feature_file is not None and not standard_gzip:
            adata = self._read_c4_matrix(pd, matrix_path)
            if 'feature_types' in adata.var:
                adata = adata[:, adata.var['feature_types'] == 'Gene Expression'].copy()
            return adata
        return sc.read_10x_mtx(str(matrix_path), var_names='gene_symbols', cache=False)

    def _read_two_column_10x_matrix(self, sc, matrix_path: Path, feature_file: Path):
        matrix_file = self._first_existing_matrix_file(matrix_path, 'matrix.mtx')
        barcode_file = self._first_existing_matrix_file(matrix_path, 'barcodes.tsv')
        features = self._read_tsv_rows(feature_file)
        barcodes = self._read_tsv_rows(barcode_file)

        if not features:
            raise ScPipelineRunnerError(f'10x 矩阵特征文件为空: {feature_file}')
        if not barcodes:
            raise ScPipelineRunnerError(f'10x 矩阵 barcode 文件为空: {barcode_file}')
        invalid_feature_row = next(
            (index for index, row in enumerate(features, start=1) if len(row) != 2),
            None,
        )
        if invalid_feature_row is not None:
            raise ScPipelineRunnerError(f'10x 两列特征文件第 {invalid_feature_row} 行列数不是 2: {feature_file}')

        adata = sc.read_mtx(str(matrix_file)).T
        if adata.n_vars != len(features) or adata.n_obs != len(barcodes):
            raise ScPipelineRunnerError(
                '10x 矩阵维度与 features/barcodes 数量不一致: '
                f'matrix=({adata.n_vars}, {adata.n_obs}), features={len(features)}, barcodes={len(barcodes)}'
            )

        gene_ids = [row[0] for row in features]
        gene_symbols = [row[1] for row in features]
        adata.obs_names = [row[0] for row in barcodes]
        adata.var_names = gene_symbols
        adata.var_names_make_unique()
        adata.var['gene_ids'] = gene_ids
        adata.var['gene_symbols'] = gene_symbols
        adata.var['feature_types'] = ['Gene Expression'] * len(features)
        return adata

    @staticmethod
    def _first_tsv_column_count(file_path: Path) -> int:
        if file_path.suffix == '.gz':
            with gzip.open(file_path, 'rt', encoding='utf-8') as handle:
                return next((len(line.rstrip('\r\n').split('\t')) for line in handle if line.strip()), 0)
        with file_path.open(encoding='utf-8') as handle:
            return next((len(line.rstrip('\r\n').split('\t')) for line in handle if line.strip()), 0)

    @staticmethod
    def _read_tsv_rows(file_path: Path) -> list[list[str]]:
        if file_path.suffix == '.gz':
            with gzip.open(file_path, 'rt', encoding='utf-8') as handle:
                return [line.rstrip('\r\n').split('\t') for line in handle if line.strip()]
        with file_path.open(encoding='utf-8') as handle:
            return [line.rstrip('\r\n').split('\t') for line in handle if line.strip()]

    def _read_c4_matrix(self, pd, matrix_path: Path):
        from anndata import AnnData
        from scipy import io as scipy_io

        matrix_file = self._first_existing_matrix_file(matrix_path, 'matrix.mtx')
        barcode_file = self._first_existing_matrix_file(matrix_path, 'barcodes.tsv')
        feature_file = (
            self._first_existing_matrix_file(matrix_path, 'features.tsv', required=False)
            or self._first_existing_matrix_file(matrix_path, 'genes.tsv')
        )

        features = pd.read_csv(feature_file, sep='\t', header=None, compression='infer')
        barcodes = pd.read_csv(barcode_file, sep='\t', header=None, compression='infer')
        if features.empty:
            raise ScPipelineRunnerError(f'C4 矩阵基因文件为空: {feature_file}')
        if barcodes.empty:
            raise ScPipelineRunnerError(f'C4 矩阵 barcode 文件为空: {barcode_file}')

        matrix = scipy_io.mmread(str(matrix_file)).tocsr()
        gene_ids = features.iloc[:, 0].astype(str)
        gene_symbols = (
            features.iloc[:, 1].fillna(gene_ids).astype(str)
            if features.shape[1] >= 2
            else gene_ids
        )
        gene_names = gene_symbols.to_list()
        barcode_names = barcodes.iloc[:, 0].astype(str).to_list()
        if matrix.shape[0] != len(gene_names) or matrix.shape[1] != len(barcode_names):
            raise ScPipelineRunnerError(
                'C4 矩阵维度与 features/barcodes 数量不一致: '
                f'matrix={matrix.shape}, features={len(gene_names)}, barcodes={len(barcode_names)}'
            )

        adata = AnnData(X=matrix.T.tocsr())
        adata.obs_names = barcode_names
        adata.var_names = gene_names
        adata.var['gene_ids'] = gene_ids.to_numpy()
        adata.var['gene_symbols'] = gene_symbols.to_numpy()
        if features.shape[1] >= 3:
            adata.var['feature_types'] = features.iloc[:, 2].astype(str).to_numpy()
        return adata

    @staticmethod
    def _first_existing_matrix_file(matrix_path: Path, filename: str, required: bool = True) -> Path | None:
        candidates = [
            matrix_path / filename,
            matrix_path / f'{filename}.gz',
        ]
        for candidate in candidates:
            if candidate.exists() and candidate.is_file():
                return candidate
        if required:
            raise ScPipelineRunnerError(f'矩阵文件不存在: {matrix_path / filename}')
        return None

    @staticmethod
    def _matrix_result_dir_name(matrix_path: Path, platform: str) -> str:
        if platform == 'c4' or matrix_path.name == 'filter_matrix':
            return 'filter_matrix'
        if matrix_path.name in {'filtered_feature_bc_matrix', 'filter_matrix'}:
            return matrix_path.name
        return 'filtered_feature_bc_matrix'

    @staticmethod
    def _matrix_dir_is_up_to_date(source_files: list[Path], dest_dir: Path) -> bool:
        if not source_files or not dest_dir.is_dir():
            return False
        dest_entries = list(dest_dir.iterdir())
        if any(entry.is_dir() for entry in dest_entries):
            return False
        dest_files = {entry.name: entry for entry in dest_entries if entry.is_file()}
        if set(dest_files) != {src.name for src in source_files}:
            return False
        for src in source_files:
            src_stat = src.stat()
            dst_stat = dest_files[src.name].stat()
            if src_stat.st_size != dst_stat.st_size or int(src_stat.st_mtime) != int(dst_stat.st_mtime):
                return False
        return True

    def _copy_sample_matrix_result(self, matrix_path: Path, sample_out: Path, platform: str) -> Path | None:
        if not matrix_path.exists() or not matrix_path.is_dir():
            return None

        dest = sample_out / self._matrix_result_dir_name(matrix_path, platform)
        try:
            if matrix_path.resolve() == dest.resolve():
                return dest
        except OSError:
            pass

        matrix_file_names = {
            'barcodes.tsv',
            'barcodes.tsv.gz',
            'features.tsv',
            'features.tsv.gz',
            'genes.tsv',
            'genes.tsv.gz',
            'matrix.mtx',
            'matrix.mtx.gz',
        }
        full_dir_copy = matrix_path.name in {'filtered_feature_bc_matrix', 'filter_matrix'}
        source_entries = list(matrix_path.iterdir())
        has_subdirs = any(item.is_dir() for item in source_entries)
        candidate_files = (
            [item for item in source_entries if item.is_file()]
            if full_dir_copy
            else [item for item in source_entries if item.is_file() and item.name in matrix_file_names]
        )
        if not has_subdirs and self._matrix_dir_is_up_to_date(candidate_files, dest):
            self._log(f'复用已同步的样本矩阵结果: {dest}')
            return dest

        if dest.exists():
            shutil.rmtree(dest)

        if full_dir_copy or not candidate_files:
            shutil.copytree(matrix_path, dest)
            self._log(f'已复制样本矩阵结果: {matrix_path} -> {dest}')
            return dest

        dest.mkdir(parents=True, exist_ok=True)
        for item in candidate_files:
            shutil.copy2(item, dest / item.name)
        self._log(f'已复制样本矩阵结果: {matrix_path} -> {dest}')
        return dest

    @staticmethod
    def _find_sample_result_file(sample_path: Path, matrix_path: Path, file_name: str) -> Path | None:
        nested_sample_path = sample_path / sample_path.name if sample_path.name else sample_path
        candidates = [
            sample_path / file_name,
            sample_path / 'outs' / file_name,
            sample_path / 'Outs' / file_name,
            sample_path / 'output' / file_name,
            nested_sample_path / 'outs' / file_name,
            nested_sample_path / 'Outs' / file_name,
            matrix_path.parent / file_name,
            matrix_path.parent.parent / file_name,
        ]
        seen: set[Path] = set()
        for candidate in candidates:
            if candidate in seen:
                continue
            seen.add(candidate)
            if candidate.exists() and candidate.is_file():
                return candidate
        return None

    def _collect_cellranger_metadata(
        self,
        samples: list[dict[str, Any]],
        out_dir: Path,
        sample_names: dict[str, str] | None = None,
    ) -> None:
        pd = self._pandas()
        metric_tables = []
        platform = self._pipeline_platform()
        for sample in samples:
            source_name = self._sample_source_name(sample) or str(sample.get('sample') or '')
            sample_name = (sample_names or {}).get(source_name, source_name)
            sample_path = Path(sample.get('path') or '')
            matrix_path = Path(sample.get('matrix_path') or sample.get('path') or '')
            if not sample_name or not sample_path.exists():
                continue

            sample_out = out_dir / sample_name
            sample_out.mkdir(parents=True, exist_ok=True)
            self._copy_sample_matrix_result(matrix_path, sample_out, platform)
            for file_name in ('metrics_summary.csv', 'web_summary.html'):
                src = self._find_sample_result_file(sample_path, matrix_path, file_name)
                if src is not None:
                    shutil.copy2(src, sample_out / file_name)

            metrics_path = sample_out / 'metrics_summary.csv'
            if metrics_path.exists():
                try:
                    metrics = pd.read_csv(metrics_path)
                    metrics.insert(0, 'sample', sample_name)
                    metric_tables.append(metrics)
                except Exception:
                    pass

        if metric_tables:
            pd.concat(metric_tables, ignore_index=True).to_csv(out_dir / 'metrics_summary.csv', index=False)
