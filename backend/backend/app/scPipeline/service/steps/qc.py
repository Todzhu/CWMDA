from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from backend.app.scPipeline.service.common import ScPipelineRunnerError, StepRunResult
from backend.app.scPipeline.service.figure_style import apply_figure_style


class ScanpyQCStepMixin:
    def _run_data_qc_analysis(self, adata, params: dict[str, Any]) -> StepRunResult:
        self._require_nonempty_data(adata, '原始数据')
        sc, plt = self._scanpy(), self._pyplot()
        out_dir = self._step_dir('data_qc')
        self._standardize_sample_group_obs(adata)
        sample_col = self._sample_col(adata)

        mt_prefix = str(params.get('mt_prefix') or 'MT-').upper()
        ribo_prefixes = tuple(
            i.strip().upper() for i in str(params.get('ribo_prefix') or 'RPS,RPL').split(',') if i.strip()
        )
        raw_qc_gene_sets = params.get('qc_gene_sets')
        if raw_qc_gene_sets is None:
            raw_qc_gene_sets = self._read_uns_json_list(
                adata,
                json_key='qc_gene_sets_config_json',
                legacy_key='qc_gene_sets_config',
                label='自定义 QC 基因集',
            )
        qc_gene_sets = self._normalize_qc_gene_sets(raw_qc_gene_sets)
        self._log(f'计算 QC 指标：mt_prefix={mt_prefix}, ribo_prefix={",".join(ribo_prefixes)}')
        adata.var['mt'] = adata.var_names.str.upper().str.startswith(mt_prefix)
        adata.var['ribo'] = adata.var_names.str.upper().str.startswith(ribo_prefixes)
        qc_vars = ['mt', 'ribo']
        normalized_var_names = adata.var_names.astype(str).str.upper()
        persisted_gene_sets = []
        for item in qc_gene_sets:
            var_key = item['key']
            normalized_genes = {gene.upper() for gene in item['genes']}
            matched_mask = normalized_var_names.isin(normalized_genes)
            matched_genes = adata.var_names[matched_mask].astype(str).tolist()
            if not matched_genes:
                raise ScPipelineRunnerError(f"自定义 QC 基因集「{item['name']}」未匹配到任何基因")
            adata.var[var_key] = matched_mask
            qc_vars.append(var_key)
            persisted_gene_sets.append({
                **item,
                'metric_key': f"pct_counts_{item['key']}",
                'matched_gene_count': len(matched_genes),
                'matched_genes': matched_genes,
            })
            self._log(f"计算自定义 QC 基因集：{item['name']}，匹配 {len(matched_genes)} 个基因")

        sc.pp.calculate_qc_metrics(adata, qc_vars=qc_vars, percent_top=None, log1p=False, inplace=True)
        adata.uns['qc_gene_sets_config_json'] = json.dumps(qc_gene_sets, ensure_ascii=False)
        adata.uns['qc_gene_sets_json'] = json.dumps(persisted_gene_sets, ensure_ascii=False)
        adata.uns.pop('qc_gene_sets_config', None)
        adata.uns.pop('qc_gene_sets', None)
        self._add_seurat_qc_aliases(adata)

        self._log('生成全样本 QC violin/scatter 图')
        self._plot_qc(adata, out_dir, 'orig_nCount_nFeature')
        custom_qc_images = self._plot_custom_qc_gene_sets(
            adata,
            persisted_gene_sets,
            out_dir,
            filename_prefix='custom_qc',
            label_prefix='Custom QC',
        )
        adata.obs.to_csv(out_dir / 'all_cell_features_raw.xls', sep='\t')
        self._export_per_sample_qc(
            adata,
            sample_col,
            out_dir,
            plot_prefix='orig_nCount_nFeature',
            global_table_name='all_cell_features_raw.xls',
            sample_table_name='cell_features_raw.xls',
        )
        qc_path = out_dir / 'qc.h5ad'
        self._log(f'写出 QC AnnData: {qc_path}')
        self._write_h5ad(adata, qc_path)
        plt.close('all')

        result_data = {
            'message': '原始数据质控完成，已输出 nGene、nUMI、线粒体比例和核糖体比例分布。',
            'stats': {
                'total_cells': int(adata.n_obs),
                'median_genes': float(adata.obs['n_genes_by_counts'].median()),
                'median_counts': float(adata.obs['total_counts'].median()),
                'median_mt_pct': float(adata.obs['pct_counts_mt'].median()),
            },
            'qc_gene_sets': persisted_gene_sets,
            'images': {
                'QC violin': self._file_url('02-Data_QC/orig_nCount_nFeature_voilon.png'),
                'QC scatter': self._file_url('02-Data_QC/orig_nCount_nFeature_scatter.png'),
                **custom_qc_images,
            },
            'files': [
                self._file_item('all_cell_features_raw.xls', '02-Data_QC/all_cell_features_raw.xls'),
            ],
            'logs': self._logs('data_qc'),
        }
        return StepRunResult(result_data=result_data, result_path=str(qc_path))

    @staticmethod
    def _add_seurat_qc_aliases(adata) -> None:
        if 'n_genes_by_counts' in adata.obs:
            adata.obs['nFeature_RNA'] = adata.obs['n_genes_by_counts']
        if 'total_counts' in adata.obs:
            adata.obs['nCount_RNA'] = adata.obs['total_counts']
        if 'pct_counts_mt' in adata.obs:
            adata.obs['percent.mito'] = adata.obs['pct_counts_mt']

    def run_cell_filter(self, params: dict[str, Any]) -> StepRunResult:
        sc, plt = self._scanpy(), self._pyplot()
        scrublet = self._scrublet()
        self._log('开始细胞过滤：读取 02-Data_QC/qc.h5ad')
        adata = self._read_h5ad('02-Data_QC/qc.h5ad')
        self._standardize_sample_group_obs(adata)
        self._add_seurat_qc_aliases(adata)
        sample_col = self._sample_col(adata)
        out_dir = self._step_dir('cell_filter')

        cells_before, genes_before = int(adata.n_obs), int(adata.n_vars)
        self._require_nonempty_data(adata, '过滤前数据')
        min_genes = int(params.get('min_genes', 200))
        min_cells = int(params.get('min_cells', 10))
        max_genes = int(
            params.get('max_genes') or params.get('upper_lim') or 7000
        )
        total_counts = int(params.get('total_counts') or params.get('max_counts') or 25000)
        pct_counts_mt = float(params.get('pct_counts_mt', 20))
        pct_counts_ribo = float(params.get('pct_counts_ribo', 100))
        if 'doublet_rate' in params and params.get('doublet_rate') is not None:
            doublet_rate = float(params['doublet_rate'])
            expected_doublet_rate = doublet_rate / 100.0
        elif 'expected_doublet_rate' in params and params.get('expected_doublet_rate') is not None:
            raw_rate = float(params['expected_doublet_rate'])
            expected_doublet_rate = raw_rate if 0 < raw_rate < 1 else raw_rate / 100.0
            doublet_rate = expected_doublet_rate * 100.0
        else:
            doublet_rate = 5.0
            expected_doublet_rate = 0.05
        auto_doublet_threshold = bool(params.get('auto_doublet_threshold', False))
        doublet_score = float(params.get('doublet_score', 0.25))
        self._log(
            '过滤参数：'
            f'min_genes={min_genes}, min_cells={min_cells}, max_genes={max_genes}, total_counts={total_counts}, '
            f'pct_counts_mt={pct_counts_mt}, pct_counts_ribo={pct_counts_ribo}, '
            f'expected_doublet_rate={expected_doublet_rate:.4f}, doublet_score={doublet_score}, '
            f'auto_doublet_threshold={auto_doublet_threshold}'
        )

        self._log(f'过滤前：{cells_before} cells, {genes_before} genes')
        sc.pp.filter_cells(adata, min_genes=min_genes)
        self._require_nonempty_data(adata, 'min_genes 过滤后')
        sc.pp.filter_genes(adata, min_cells=min_cells)
        self._require_nonempty_data(adata, 'min_cells 过滤后')

        # Apply all cell-level QC thresholds via a single boolean mask to avoid 4x full-matrix copies.
        keep_mask = (adata.obs['n_genes_by_counts'] <= max_genes)
        if 'total_counts' in adata.obs:
            keep_mask = keep_mask & (adata.obs['total_counts'] <= total_counts)
        keep_mask = keep_mask & (adata.obs['pct_counts_mt'] <= pct_counts_mt)
        keep_mask = keep_mask & (adata.obs['pct_counts_ribo'] <= pct_counts_ribo)
        adata = adata[keep_mask, :].copy()
        self._log(f'基础过滤后：{adata.n_obs} cells, {adata.n_vars} genes')
        self._require_nonempty_data(adata, '基础过滤后')

        custom_filter_audit = []
        persisted_gene_sets = self._read_uns_json_list(
            adata,
            json_key='qc_gene_sets_json',
            legacy_key='qc_gene_sets',
            label='已计算的 QC 基因集',
        )
        gene_sets_by_key = {
            str(item.get('key')): item
            for item in persisted_gene_sets
            if isinstance(item, dict) and item.get('key')
        }
        enabled_rules = [rule for rule in self._normalize_gene_set_filters(params.get('gene_set_filters')) if rule['enabled']]
        if enabled_rules:
            custom_mask = adata.obs.index.notna()
            for rule in enabled_rules:
                gene_set = gene_sets_by_key.get(rule['key'])
                if not gene_set:
                    raise ScPipelineRunnerError(f"未找到已计算的 QC 基因集：{rule['key']}；请先重新执行数据导入")
                metric_key = str(gene_set.get('metric_key') or f"pct_counts_{rule['key']}")
                if metric_key not in adata.obs:
                    raise ScPipelineRunnerError(f"QC 指标不存在：{metric_key}；请先重新执行数据导入")
                before_count = int(custom_mask.sum())
                custom_mask = custom_mask & (adata.obs[metric_key] <= rule['max_pct'])
                after_count = int(custom_mask.sum())
                if after_count == 0:
                    raise ScPipelineRunnerError(f"QC 基因集 {rule['key']} 过滤后无可用数据，请放宽过滤阈值")
                audit_item = {
                    'key': rule['key'],
                    'name': str(gene_set.get('name') or rule['key']),
                    'metric_key': metric_key,
                    'max_pct': rule['max_pct'],
                    'matched_gene_count': int(gene_set.get('matched_gene_count') or 0),
                    'cells_before': before_count,
                    'cells_removed': before_count - after_count,
                    'cells_after': after_count,
                }
                custom_filter_audit.append(audit_item)
                self._log(
                    f"应用自定义基因集过滤：{audit_item['name']} <= {rule['max_pct']}%，"
                    f"剔除 {audit_item['cells_removed']} 个细胞"
                )
            adata = adata[custom_mask, :].copy()
            self._require_nonempty_data(adata, '自定义基因集过滤后')

        scrublet_by_sample = []
        adata.obs['scrublet_score'] = 0.0
        adata.obs['doublet'] = False
        requested_n_prin_comps = 20
        for sample in adata.obs[sample_col].drop_duplicates().values:
            sample_adata = adata[adata.obs[sample_col] == sample]
            self._log(f'运行 Scrublet 双细胞检测：sample={sample}, cells={sample_adata.n_obs}')
            if sample_adata.n_obs < 10 or sample_adata.n_vars < 2:
                raise ScPipelineRunnerError(
                    f'样本 {sample} 仅剩 {sample_adata.n_obs} 个细胞、{sample_adata.n_vars} 个基因；'
                    '不足以运行当前 Scrublet 检测（样本细胞数需 >= 10）。请检查过滤阈值，未跳过双细胞检测。'
                )

            def run_scrublet(n_prin_comps: int) -> tuple[Any, Any, Any]:
                scrub = scrublet.Scrublet(
                    sample_adata.X,
                    expected_doublet_rate=expected_doublet_rate,
                    random_state=0,
                )
                scores_val, pred_val = scrub.scrub_doublets(
                    min_counts=2,
                    min_cells=3,
                    min_gene_variability_pctl=85,
                    n_prin_comps=n_prin_comps,
                    verbose=False,
                )
                return scrub, scores_val, pred_val

            try:
                scrub, scores, auto_predictions = run_scrublet(requested_n_prin_comps)
            except ValueError as exc:
                retry_n_prin_comps = self._scrublet_retry_components(
                    requested_n_prin_comps,
                    exc,
                )
                if retry_n_prin_comps is None:
                    raise ScPipelineRunnerError(
                        f'样本 {sample} 的 Scrublet 检测失败（{sample_adata.n_obs} cells, '
                        f'{sample_adata.n_vars} genes）：{exc}。请检查样本规模和过滤阈值。'
                    ) from exc
                self._log(
                    f'样本 {sample} 经 Scrublet 内部高变基因筛选后维度不足；'
                    f'将 PCA 主成分从 {requested_n_prin_comps} 自动调整为 {retry_n_prin_comps} 后重试。'
                )
                try:
                    scrub, scores, auto_predictions = run_scrublet(retry_n_prin_comps)
                except ValueError as retry_exc:
                    raise ScPipelineRunnerError(
                        f'样本 {sample} 的 Scrublet 降维重试失败（{sample_adata.n_obs} cells, '
                        f'{sample_adata.n_vars} genes）：{retry_exc}。请检查样本规模和过滤阈值。'
                    ) from retry_exc

            auto_threshold = getattr(scrub, 'threshold_', None)
            if auto_doublet_threshold and auto_predictions is not None and auto_threshold is not None:
                predictions = auto_predictions
                effective_threshold = float(auto_threshold)
                self._log(f'样本 {sample} 使用 Scrublet 自动双峰阈值：{effective_threshold:.4f}')
            else:
                predictions = scores > doublet_score
                effective_threshold = doublet_score
            adata.obs.loc[sample_adata.obs_names, 'scrublet_score'] = scores
            adata.obs.loc[sample_adata.obs_names, 'doublet'] = predictions
            scrublet_by_sample.append({
                'sample': str(sample),
                'scores': scores,
                'doublets': predictions,
                'threshold': effective_threshold,
            })
        adata.obs['scrublet_score'] = adata.obs['scrublet_score'].astype(float)
        adata.obs['doublet'] = adata.obs['doublet'].astype(bool)
        self._plot_scrublet_scores(scrublet_by_sample, doublet_score, out_dir)
        adata = adata[adata.obs['doublet'] == False, :].copy()  # noqa: E712
        self._log(f'去除双细胞后：{adata.n_obs} cells, {adata.n_vars} genes')
        self._require_nonempty_data(adata, '去除双细胞后')
        if 'n_genes' in adata.obs:
            del adata.obs['n_genes']
        if hasattr(sc.pp, 'calculate_qc_metrics'):
            qc_vars = [
                key
                for key in ['mt', 'ribo', *[str(item.get('key') or '') for item in persisted_gene_sets]]
                if key and key in adata.var
            ]
            sc.pp.calculate_qc_metrics(adata, qc_vars=qc_vars, percent_top=None, log1p=False, inplace=True)
        self._add_seurat_qc_aliases(adata)

        self._log('生成过滤后 QC violin/scatter 图')
        self._plot_qc(adata, out_dir, 'filtered_nCount_nFeature')
        filtered_custom_qc_images = self._plot_custom_qc_gene_sets(
            adata,
            persisted_gene_sets,
            out_dir,
            filename_prefix='filtered_custom_qc',
            label_prefix='Filtered custom QC',
        )
        adata.obs.to_csv(out_dir / 'all_cell_features_filtered.xls', sep='\t')
        self._export_per_sample_qc(
            adata,
            sample_col,
            out_dir,
            plot_prefix='filtered_nCount_nFeature',
            global_table_name='all_cell_features_filtered.xls',
            sample_table_name='cell_features_filtered.xls',
        )
        filtered_path = out_dir / 'filtered.h5ad'
        self._log(f'写出过滤后 AnnData: {filtered_path}')
        self._write_h5ad(adata, filtered_path)
        plt.close('all')

        result_data = {
            'message': '细胞过滤完成，低质量细胞和疑似双细胞已剔除。',
            'stats': {
                'cells_before': cells_before,
                'cells_after': int(adata.n_obs),
                'genes_before': genes_before,
                'genes_after': int(adata.n_vars),
                'max_genes': max_genes,
                'total_counts': total_counts,
                'pct_counts_mt': pct_counts_mt,
                'pct_counts_ribo': pct_counts_ribo,
                'doublet_rate': doublet_rate,
                'doublet_score': doublet_score,
            },
            'tables': {
                'gene_set_filter_audit': {
                    'columns': ['基因集', '阈值(%)', '匹配基因数', '过滤前细胞数', '剔除细胞数', '过滤后细胞数'],
                    'data': [
                        {
                            '基因集': item['name'],
                            '阈值(%)': item['max_pct'],
                            '匹配基因数': item['matched_gene_count'],
                            '过滤前细胞数': item['cells_before'],
                            '剔除细胞数': item['cells_removed'],
                            '过滤后细胞数': item['cells_after'],
                        }
                        for item in custom_filter_audit
                    ],
                },
            },
            'images': {
                'Filtered violin': self._file_url('03-Cell_filter/filtered_nCount_nFeature_voilon.png'),
                'Filtered scatter': self._file_url('03-Cell_filter/filtered_nCount_nFeature_scatter.png'),
                'Scrublet plot': self._file_url('03-Cell_filter/scrublet_plot.png'),
                **filtered_custom_qc_images,
            },
            'files': [
                self._file_item('all_cell_features_filtered.xls', '03-Cell_filter/all_cell_features_filtered.xls'),
            ],
            'logs': self._logs('cell_filter'),
        }
        return StepRunResult(result_data=result_data, result_path=str(filtered_path))

    @staticmethod
    def _require_nonempty_data(adata, stage: str) -> None:
        if adata.n_obs == 0 or adata.n_vars == 0:
            raise ScPipelineRunnerError(
                f'{stage}无可用数据：{adata.n_obs} cells, {adata.n_vars} genes。请检查输入或调整过滤阈值。'
            )

    def _plot_custom_qc_gene_sets(
        self,
        adata,
        gene_sets: list[dict[str, Any]],
        out_dir: Path,
        *,
        filename_prefix: str,
        label_prefix: str,
    ) -> dict[str, str]:
        if not gene_sets:
            return {}

        apply_figure_style(frame='open', sizes=(9, 8, 7))
        sc, plt = self._scanpy(), self._pyplot()
        sample_col = self._sample_col(adata)
        sample_counts = adata.obs[sample_col].astype(str).value_counts().to_dict()
        images = {}
        for item in gene_sets:
            key = str(item.get('key') or '')
            name = str(item.get('name') or key)
            metric_key = str(item.get('metric_key') or f'pct_counts_{key}')
            if not key or metric_key not in adata.obs:
                continue

            fig, ax = plt.subplots(figsize=(max(7.2, min(16, adata.obs[sample_col].nunique() * 1.0)), 5.2))
            sc.pl.violin(
                adata,
                keys=metric_key,
                groupby=sample_col,
                jitter=0,
                rotation=45,
                stripplot=False,
                show=False,
                ax=ax,
            )
            ax.set_title(f'{name} expression fraction by sample', loc='left', pad=10)
            ax.set_xlabel('Sample')
            ax.set_ylabel(f'{name} counts (%)')
            tick_labels = []
            for tick in ax.get_xticklabels():
                sample = tick.get_text()
                tick_labels.append(f'{sample}\nn={sample_counts.get(sample, 0):,} cells')
            ax.set_xticks(ax.get_xticks())
            ax.set_xticklabels(tick_labels, rotation=45, ha='right')
            ax.margins(y=0.04)
            fig.tight_layout()

            path_without_suffix = out_dir / f'{filename_prefix}_{key}'
            self._save_fig(plt, path_without_suffix, width=fig.get_figwidth(), height=fig.get_figheight())
            images[f'{label_prefix} · {name}'] = self._file_url(
                f'{out_dir.name}/{filename_prefix}_{key}.png'
            )
            self._log(f'生成自定义 QC 图：{name} ({metric_key})')
        return images

    @staticmethod
    def _read_uns_json_list(
        adata,
        *,
        json_key: str,
        legacy_key: str,
        label: str,
    ) -> list[Any]:
        raw_value = adata.uns.get(json_key)
        if raw_value is None:
            raw_value = adata.uns.get(legacy_key)
        if raw_value is None:
            return []
        if isinstance(raw_value, bytes):
            raw_value = raw_value.decode('utf-8')
        if isinstance(raw_value, str):
            try:
                raw_value = json.loads(raw_value)
            except json.JSONDecodeError as exc:
                raise ScPipelineRunnerError(f'{label}元数据损坏') from exc
        if not isinstance(raw_value, list):
            raise ScPipelineRunnerError(f'{label}元数据格式错误')
        return raw_value

    @staticmethod
    def _normalize_qc_gene_sets(raw_sets: Any) -> list[dict[str, Any]]:
        if raw_sets is None:
            return []
        if not isinstance(raw_sets, list):
            raise ScPipelineRunnerError('自定义 QC 基因集格式错误')
        if len(raw_sets) > 12:
            raise ScPipelineRunnerError('最多支持 12 个自定义 QC 基因集')

        normalized = []
        used_keys = set()
        for index, raw_item in enumerate(raw_sets, start=1):
            if not isinstance(raw_item, dict):
                raise ScPipelineRunnerError('自定义 QC 基因集格式错误')
            name = str(raw_item.get('name') or '').strip()
            key = str(raw_item.get('key') or f'custom_{index}').strip().lower()
            if not name:
                raise ScPipelineRunnerError('自定义 QC 基因集名称不能为空')
            if not re.fullmatch(r'[a-z][a-z0-9_]{0,47}', key):
                raise ScPipelineRunnerError(f'自定义 QC 基因集 key 非法：{key}')
            if key in {'mt', 'ribo'} or key in used_keys:
                raise ScPipelineRunnerError(f'自定义 QC 基因集 key 重复或保留：{key}')
            raw_genes = raw_item.get('genes') or []
            if isinstance(raw_genes, str):
                raw_genes = re.split(r'[，,\s]+', raw_genes)
            if not isinstance(raw_genes, list):
                raise ScPipelineRunnerError(f'自定义 QC 基因集「{name}」的基因列表格式错误')
            genes = []
            seen_genes = set()
            for gene in raw_genes:
                clean_gene = str(gene).strip()
                normalized_gene = clean_gene.upper()
                if clean_gene and normalized_gene not in seen_genes:
                    genes.append(clean_gene)
                    seen_genes.add(normalized_gene)
            if not genes:
                raise ScPipelineRunnerError(f'自定义 QC 基因集「{name}」至少需要一个基因')
            if len(genes) > 500:
                raise ScPipelineRunnerError(f'自定义 QC 基因集「{name}」最多支持 500 个基因')
            normalized.append({'key': key, 'name': name, 'genes': genes})
            used_keys.add(key)
        return normalized

    @staticmethod
    def _normalize_gene_set_filters(raw_filters: Any) -> list[dict[str, Any]]:
        if raw_filters is None:
            return []
        if not isinstance(raw_filters, list):
            raise ScPipelineRunnerError('基因集过滤参数格式错误')
        normalized = []
        seen_keys = set()
        for raw_item in raw_filters:
            if not isinstance(raw_item, dict):
                raise ScPipelineRunnerError('基因集过滤参数格式错误')
            key = str(raw_item.get('key') or '').strip().lower()
            if not re.fullmatch(r'[a-z][a-z0-9_]{0,47}', key) or key in seen_keys:
                raise ScPipelineRunnerError(f'基因集过滤 key 非法或重复：{key}')
            enabled = bool(raw_item.get('enabled'))
            try:
                max_pct = float(raw_item.get('max_pct', 100))
            except (TypeError, ValueError) as exc:
                raise ScPipelineRunnerError(f'基因集过滤阈值非法：{key}') from exc
            if not 0 <= max_pct <= 100:
                raise ScPipelineRunnerError(f'基因集过滤阈值必须在 0 到 100 之间：{key}')
            normalized.append({'key': key, 'enabled': enabled, 'max_pct': max_pct})
            seen_keys.add(key)
        return normalized

    @staticmethod
    def _scrublet_retry_components(requested: int, error: ValueError) -> int | None:
        """Return an ARPACK-safe PCA dimension for a Scrublet retry.

        Scrublet selects highly variable genes internally, so the matrix passed
        to PCA can be narrower than the input AnnData matrix.  ARPACK requires
        the number of components to be strictly below the smaller matrix
        dimension.
        """
        match = re.search(r'min\(n_samples, n_features\)=(\d+)', str(error))
        if not match:
            return None
        pca_dimension_limit = int(match.group(1))
        retry_components = min(requested, pca_dimension_limit - 1)
        return retry_components if retry_components >= 1 else None

    def _export_per_sample_qc(
        self,
        adata,
        sample_col: str,
        out_dir: Path,
        *,
        plot_prefix: str,
        global_table_name: str,
        sample_table_name: str,
    ) -> None:
        samples = adata.obs[sample_col].drop_duplicates().tolist()
        if len(samples) == 1:
            sample = samples[0]
            self._log(f'单样本模式：直接复用全样本 QC 图和表格到样本目录 {sample}')
            self._validate_sample_label(str(sample))
            sample_dir = out_dir / str(sample)
            sample_dir.mkdir(parents=True, exist_ok=True)
            for suffix in ('voilon.png', 'voilon.pdf', 'scatter.png', 'scatter.pdf'):
                src_plot = out_dir / f'{plot_prefix}_{suffix}'
                if src_plot.exists():
                    shutil.copy2(src_plot, sample_dir / src_plot.name)
            src_table = out_dir / global_table_name
            if src_table.exists():
                shutil.copy2(src_table, sample_dir / sample_table_name)
            else:
                adata.obs.to_csv(sample_dir / sample_table_name, sep='\t')
            return

        for sample in samples:
            self._log(f'生成样本 {sample} 的 QC 图和 {sample_table_name}')
            self._validate_sample_label(str(sample))
            sample_dir = out_dir / str(sample)
            sample_dir.mkdir(parents=True, exist_ok=True)
            sample_adata = adata[adata.obs[sample_col] == sample]
            self._plot_qc(sample_adata, sample_dir, plot_prefix)
            sample_adata.obs.to_csv(sample_dir / sample_table_name, sep='\t')

    def _plot_qc(self, adata, out_dir: Path, prefix: str) -> None:
        sc, plt = self._scanpy(), self._pyplot()
        sample_col = self._sample_col(adata)
        sc.pl.violin(adata, ['n_genes_by_counts', 'total_counts', 'pct_counts_mt', 'pct_counts_ribo'], jitter=0, groupby=sample_col, rotation=90, multi_panel=True, show=False)
        self._save_fig(plt, out_dir / f'{prefix}_voilon', width=25, height=10)
        fig, (ax1, ax2) = plt.subplots(nrows=1, ncols=2, figsize=(16, 8))
        sc.pl.scatter(adata, x='total_counts', y='pct_counts_mt', color=sample_col, legend_loc='none', ax=ax1, show=False)
        sc.pl.scatter(adata, x='total_counts', y='n_genes_by_counts', color=sample_col, ax=ax2, show=False)
        self._save_fig(plt, out_dir / f'{prefix}_scatter', width=16, height=8)

    def _plot_scrublet_scores(self, sample_results: list[dict[str, Any]], threshold: float, out_dir: Path) -> None:
        plt = self._pyplot()
        np = self._numpy()
        valid_results = []
        for result in sample_results:
            scores = np.asarray(result.get('scores', []), dtype=float)
            doublets = np.asarray(result.get('doublets', []), dtype=bool)
            if scores.size == 0:
                continue
            valid_results.append({
                'sample': str(result.get('sample') or 'sample'),
                'scores': scores,
                'doublets': doublets,
                'threshold': float(result.get('threshold', threshold)),
            })

        if not valid_results:
            fig, ax = plt.subplots(figsize=(8, 5))
            ax.text(0.5, 0.5, 'No Scrublet scores', ha='center', va='center', transform=ax.transAxes)
            ax.set_axis_off()
            self._save_fig(plt, out_dir / 'scrublet_plot', width=8, height=5)
            return

        sample_count = len(valid_results)
        ncols = 2 if sample_count > 1 else 1
        nrows = int(np.ceil(sample_count / ncols))
        fig, axes = plt.subplots(
            nrows=nrows,
            ncols=ncols,
            figsize=(7.2 * ncols, 4.2 * nrows),
            squeeze=False,
        )

        all_scores = np.concatenate([result['scores'] for result in valid_results])
        score_max = max(float(np.nanmax(all_scores)), threshold)
        bins = np.linspace(0, min(max(score_max * 1.08, threshold * 1.2, 0.05), 1.0), 48)

        for index, result in enumerate(valid_results):
            ax = axes[index // ncols][index % ncols]
            scores = result['scores']
            doublets = result['doublets']
            singlet_scores = scores[~doublets]
            doublet_scores = scores[doublets]
            if singlet_scores.size > 0:
                ax.hist(singlet_scores, bins=bins, alpha=0.72, color='#2563eb', label=f'Singlets ({singlet_scores.size})')
            if doublet_scores.size > 0:
                ax.hist(doublet_scores, bins=bins, alpha=0.72, color='#ef4444', label=f'Doublets ({doublet_scores.size})')
            sample_threshold = float(result.get('threshold', threshold))
            ax.axvline(sample_threshold, color='#111827', linestyle='--', linewidth=1.2, label=f'Threshold {sample_threshold:g}')
            ax.set_title(result['sample'], loc='left', pad=8)
            ax.set_xlabel('Scrublet doublet score')
            ax.set_ylabel('Cell count')
            ax.grid(False)
            for spine in ax.spines.values():
                spine.set_visible(False)
            ax.legend(frameon=False, loc='upper right')

        for index in range(sample_count, nrows * ncols):
            axes[index // ncols][index % ncols].set_axis_off()

        fig.suptitle('Scrublet doublet score distribution by sample', y=1.0)
        self._save_fig(plt, out_dir / 'scrublet_plot', width=7.2 * ncols, height=4.2 * nrows)
