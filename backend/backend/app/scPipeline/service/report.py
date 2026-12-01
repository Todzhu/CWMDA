from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from backend.app.scPipeline.service.common import BASE_PATH, ScPipelineRunnerError, StepRunResult

RDS_EXPORT_CONTRACT = 'layers-counts-x-data-v1'


def _resource_root() -> Path:
    return BASE_PATH / 'app' / 'scPipeline' / 'resources'


class ReportMixin:
    def run_report(self, params: dict[str, Any]) -> StepRunResult:
        project_title = str(params.get('project_title') or params.get('project_name') or '').strip()
        project_id = str(params.get('project_id') or (self.pipeline.metadata_json or {}).get('project_id') or '').strip()
        customer_unit = str(params.get('customer_unit') or params.get('paddress') or '')
        customer_name = str(params.get('customer_name') or params.get('pcustmor') or '')
        missing_fields = [
            label
            for label, value in {
                '项目编号': project_id,
                '项目名称': project_title,
                '客户单位': customer_unit,
                '客户姓名': customer_name,
            }.items()
            if not str(value).strip()
        ]
        if missing_fields:
            raise ScPipelineRunnerError(f'报告生成参数缺失：{"、".join(missing_fields)}')

        self._log('开始报告生成：读取 06-Cell_type_annotation/result.h5ad 元数据')
        adata = self._read_h5ad('06-Cell_type_annotation/result.h5ad', backed='r')
        try:
            self._standardize_sample_group_obs(adata)
            cell_count = int(adata.n_obs)
            gene_count = int(adata.n_vars)
            cell_types = (
                ', '.join(map(str, sorted(adata.obs['cell_type'].drop_duplicates().tolist())))
                if 'cell_type' in adata.obs
                else ''
            )
            report_context = self._report_context(
                adata=adata,
                project_id=project_id,
                project_title=str(project_title),
                customer_unit=customer_unit,
                customer_name=customer_name,
                cell_types=cell_types,
            )
        finally:
            backing_file = getattr(adata, 'file', None)
            if backing_file is not None and hasattr(backing_file, 'close'):
                backing_file.close()

        out_dir = self.output_root
        result_rds_path = self.output_root / 'result.rds'
        self._convert_result_h5ad_to_seurat_rds(result_rds_path)
        self._log('写出单细胞分析 report.rmd')
        self._write_report_rmd(report_context)
        report_path = out_dir / 'report.html'
        self._log('使用平台 R Markdown 模板渲染 HTML 报告')
        self._render_report_html(report_path)
        legacy_zip_path = self.output_root / 'sc_pipeline_results.zip'
        if legacy_zip_path.exists():
            self._log(f'清理旧版结果压缩包: {legacy_zip_path}')
            self._remove_file(legacy_zip_path)

        result_data = {
            'message': '报告生成完成，可预览 HTML 报告。',
            'stats': {'cell_count': cell_count, 'gene_count': gene_count},
            'files': [
                self._file_item('report.html', 'report.html', 'html'),
                self._file_item('result.rds', 'result.rds', 'rds'),
            ],
            'logs': self._logs('report'),
        }
        return StepRunResult(result_data=result_data, result_path=str(report_path))

    def _report_context(
        self,
        adata,
        project_id: str,
        project_title: str,
        customer_unit: str,
        customer_name: str,
        cell_types: str,
    ) -> dict[str, Any]:
        cluster_key = self._cluster_key({}, adata)
        raw_cells = self._count_table_rows(self.output_root / '02-Data_QC' / 'all_cell_features_raw.xls') or adata.n_obs
        filtered_cells = self._count_table_rows(self.output_root / '03-Cell_filter' / 'all_cell_features_filtered.xls') or adata.n_obs
        try:
            sample_count = int(adata.obs[self._sample_col(adata)].nunique())
        except ScPipelineRunnerError:
            sample_count = len(self._samples())
        cluster_count = int(adata.obs[cluster_key].nunique())
        gene_count = int(adata.n_vars)
        filter_rate = (filtered_cells / raw_cells * 100) if raw_cells else 0
        cell_type_count = int(adata.obs['cell_type'].nunique()) if 'cell_type' in adata.obs else 0
        top_cell_types = ''
        major_cell_type = ''
        if 'cell_type' in adata.obs:
            counts = adata.obs['cell_type'].value_counts()
            if not counts.empty:
                major_cell_type = str(counts.index[0])
                top_cell_types = ', '.join(
                    f'{cell_type}({int(count)})'
                    for cell_type, count in counts.head(5).items()
                )
        marker_count = self._count_table_rows(self.output_root / '05-Marker_gene_analysis' / 'all_cluster_marker.xls')
        platform_context = self._platform_report_context()
        return {
            'pid': project_id,
            'ptitle': project_title,
            'report_title': project_title or f'{project_id} 单细胞转录组分析报告',
            'paddress': customer_unit,
            'pcustmor': customer_name,
            'num_sample': str(sample_count),
            'organism': str(self.pipeline.species or 'human'),
            **platform_context,
            'cell_num_raw': str(raw_cells),
            'cell_num_after_filter': str(filtered_cells),
            'filter_rate': f'{filter_rate:.1f}%',
            'gene_count': str(gene_count),
            'cluster_num': str(cluster_count),
            'cluster_method': cluster_key,
            'cell_types': cell_types,
            'cell_type_count': str(cell_type_count),
            'major_cell_type': major_cell_type or 'NA',
            'top_cell_types': top_cell_types or 'NA',
            'marker_count': str(marker_count),
        }

    def _platform_report_context(self) -> dict[str, str]:
        metadata = self.pipeline.metadata_json or {}
        platform = str(metadata.get('tissue') or '10x').strip().lower()
        resource_root = _resource_root()
        texts_path = resource_root / 'platform_texts.json'
        if not texts_path.exists():
            raise ScPipelineRunnerError(f'未找到平台文案配置: {texts_path}')
        platform_texts = json.loads(texts_path.read_text(encoding='utf-8'))
        selected = dict(platform_texts.get(platform) or platform_texts['10x'])
        for key in ('platform_tech_route_image', 'platform_experiment_image'):
            if key in selected:
                selected[key] = str(resource_root / selected[key])
        return selected

    @staticmethod
    def _count_table_rows(path: Path) -> int:
        if not path.exists():
            return 0
        with path.open('r', encoding='utf-8', errors='ignore') as handle:
            return max(sum(1 for _ in handle) - 1, 0)

    def _write_report_rmd(self, context: dict[str, Any]) -> None:
        template_path = _resource_root() / 'template' / 'report.rmd'
        if not template_path.exists():
            raise ScPipelineRunnerError(f'未找到单细胞报告模板: {template_path}')
        (self.output_root / 'report_context.json').write_text(
            json.dumps({**context, 'resource_root': str(_resource_root())}, ensure_ascii=False, indent=2),
            encoding='utf-8',
        )
        temporary_rmd = self.output_root / '.report.rmd'
        shutil.copyfile(template_path, temporary_rmd)
        temporary_rmd.replace(self.output_root / 'report.rmd')

    def _render_report_html(self, report_path: Path) -> None:
        rscript = self._rscript_executable()
        temporary_html = report_path.with_name('.report-render.html')
        expression = (
            "rmarkdown::render("
            f"input={json.dumps(str(self.output_root / 'report.rmd'))},"
            f"output_file={json.dumps(temporary_html.name)},"
            f"output_dir={json.dumps(str(self.output_root))},"
            "quiet=TRUE"
            ")"
        )
        completed = subprocess.run(
            [rscript, '-e', expression],
            cwd=str(self.output_root),
            capture_output=True,
            text=True,
            check=False,
            env=self._r_render_env(),
        )
        if completed.returncode != 0 or not temporary_html.exists():
            detail = self._conda_error_detail('单细胞 R Markdown 报告渲染失败', completed.stdout, completed.stderr)
            raise ScPipelineRunnerError(detail)
        temporary_html.replace(report_path)

    @staticmethod
    def _rds_stamp_path(result_rds_path: Path) -> Path:
        return result_rds_path.parent / '.downloads' / 'result_rds_stamp.json'

    def _rds_stamp_payload(self, result_h5ad_path: Path, result_rds_path: Path) -> dict[str, Any]:
        h5ad_stat = result_h5ad_path.stat()
        rds_stat = result_rds_path.stat()
        return {
            'conversion_contract': RDS_EXPORT_CONTRACT,
            'h5ad_mtime_ns': h5ad_stat.st_mtime_ns,
            'h5ad_size': h5ad_stat.st_size,
            'rds_mtime_ns': rds_stat.st_mtime_ns,
            'rds_size': rds_stat.st_size,
            'compute_tsne': bool(self._saved_cluster_params({}).get('compute_tsne', True)),
        }

    def _rds_stamp_matches(self, result_h5ad_path: Path, result_rds_path: Path) -> bool:
        stamp_path = self._rds_stamp_path(result_rds_path)
        if not stamp_path.exists():
            return False
        try:
            saved = json.loads(stamp_path.read_text(encoding='utf-8'))
            return saved == self._rds_stamp_payload(result_h5ad_path, result_rds_path)
        except (OSError, ValueError):
            return False

    def _write_rds_stamp(self, result_h5ad_path: Path, result_rds_path: Path) -> None:
        stamp_path = self._rds_stamp_path(result_rds_path)
        try:
            stamp_path.parent.mkdir(parents=True, exist_ok=True)
            temporary_stamp = stamp_path.with_suffix('.tmp')
            temporary_stamp.write_text(
                json.dumps(self._rds_stamp_payload(result_h5ad_path, result_rds_path), indent=2),
                encoding='utf-8',
            )
            temporary_stamp.replace(stamp_path)
        except OSError:
            pass

    def _convert_result_h5ad_to_seurat_rds(self, result_rds_path: Path) -> None:
        result_h5ad_path = self.output_root / '06-Cell_type_annotation' / 'result.h5ad'
        if result_rds_path.exists() and result_rds_path.stat().st_mtime >= result_h5ad_path.stat().st_mtime:
            if self._rds_stamp_matches(result_h5ad_path, result_rds_path):
                self._log(f'已存在最新 Seurat RDS（指纹匹配）: {result_rds_path}')
                return

        result_rds_path.parent.mkdir(parents=True, exist_ok=True)
        script_path = self._h5ad_to_seurat_r_script_path()
        rscript = self._seurat_rds_rscript_executable()
        self._log(f'使用 rpy 环境转换 result.h5ad 为 Seurat RDS: result.rds ({rscript})')
        completed = subprocess.run(
            [
                rscript,
                str(script_path),
                str(result_h5ad_path),
                str(result_rds_path),
            ],
            cwd=str(result_rds_path.parent),
            capture_output=True,
            text=True,
            check=False,
            env=self._r_render_env(),
        )
        if completed.returncode != 0 or not result_rds_path.exists():
            detail = self._conda_error_detail('result.h5ad 转换 Seurat RDS 失败', completed.stdout, completed.stderr)
            raise ScPipelineRunnerError(detail)
        self._write_rds_stamp(result_h5ad_path, result_rds_path)

    @staticmethod
    def _seurat_rds_rscript_executable() -> str:
        settings_rds_bin = ''
        settings_qc_bin = ''
        try:
            from backend.core.conf import settings

            settings_rds_bin = settings.SC_PIPELINE_RDS_RSCRIPT_BIN or ''
            settings_qc_bin = settings.SC_QC_RSCRIPT_BIN or ''
        except ModuleNotFoundError:
            pass

        candidates = [
            os.environ.get('SCPIPELINE_RDS_RSCRIPT_EXE'),
            os.environ.get('SC_PIPELINE_RDS_RSCRIPT_BIN'),
            settings_rds_bin,
            os.environ.get('SC_QC_RSCRIPT_BIN'),
            settings_qc_bin,
            str(Path.home() / 'mambaforge' / 'envs' / 'rpy' / 'bin' / 'Rscript'),
            str(Path.home() / 'miniforge3' / 'envs' / 'rpy' / 'bin' / 'Rscript'),
            str(Path.home() / 'miniconda3' / 'envs' / 'rpy' / 'bin' / 'Rscript'),
            str(Path.home() / 'anaconda3' / 'envs' / 'rpy' / 'bin' / 'Rscript'),
            shutil.which('Rscript'),
        ]
        for raw in candidates:
            if not raw:
                continue
            candidate = Path(raw)
            if candidate.exists():
                return str(candidate)
        raise ScPipelineRunnerError('未找到 Seurat RDS 转换用 Rscript，请配置 SC_PIPELINE_RDS_RSCRIPT_BIN')

    @staticmethod
    def _h5ad_to_seurat_r_script_path() -> Path:
        script_path = _resource_root() / 'scripts' / 'convert_h5ad_to_seurat.R'
        if not script_path.exists():
            raise ScPipelineRunnerError(f'未找到 Seurat RDS 转换脚本: {script_path}')
        return script_path

    @staticmethod
    def _rscript_executable() -> str:
        configured = os.environ.get('SCPIPELINE_RSCRIPT_EXE')
        if configured:
            return configured
        from backend.app.scPipeline.service.scanpy_runner import ScanpyPipelineRunner

        conda_python = ScanpyPipelineRunner._conda_python_executable()
        if conda_python:
            candidate = Path(conda_python).with_name('Rscript')
            if candidate.exists():
                return str(candidate)
        rscript = shutil.which('Rscript')
        if rscript:
            return rscript
        raise ScPipelineRunnerError('未找到 Rscript，无法使用单细胞 R Markdown 模板生成报告')

    @staticmethod
    def _r_render_env() -> dict[str, str]:
        from backend.utils.process_env import sanitized_subprocess_env

        env = sanitized_subprocess_env()
        from backend.app.scPipeline.service.scanpy_runner import ScanpyPipelineRunner

        pandoc_dir = ScanpyPipelineRunner._pandoc_dir()
        if pandoc_dir:
            env.setdefault('RSTUDIO_PANDOC', str(pandoc_dir))
            env['PATH'] = f'{pandoc_dir}{os.pathsep}{env.get("PATH", "")}'
        return env

    @staticmethod
    def _pandoc_dir() -> Path | None:
        configured_dir = os.environ.get('SCPIPELINE_PANDOC_DIR')
        if configured_dir:
            return Path(configured_dir)
        configured_exe = os.environ.get('SCPIPELINE_PANDOC_EXE')
        if configured_exe:
            return Path(configured_exe).parent
        pandoc = shutil.which('pandoc')
        if pandoc:
            return Path(pandoc).parent
        from backend.app.scPipeline.service.scanpy_runner import ScanpyPipelineRunner

        conda_python = ScanpyPipelineRunner._conda_python_executable()
        candidates = []
        if conda_python:
            candidates.append(Path(conda_python).with_name('pandoc'))
        candidates.extend(
            [
                Path.home() / 'mambaforge' / 'envs' / 'fba' / 'bin' / 'pandoc',
                Path.home() / 'miniforge3' / 'envs' / 'fba' / 'bin' / 'pandoc',
                Path.home() / 'miniconda3' / 'envs' / 'fba' / 'bin' / 'pandoc',
                Path.home() / 'anaconda3' / 'envs' / 'fba' / 'bin' / 'pandoc',
            ]
        )
        for candidate in candidates:
            if candidate.exists():
                return candidate.parent
        return None
