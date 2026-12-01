from __future__ import annotations

import math
import shutil
from typing import Any

from backend.app.scPipeline.service.common import ScPipelineRunnerError, StepRunResult


class ScanpyMarkerStepMixin:
    def run_marker_gene(self, params: dict[str, Any]) -> StepRunResult:
        sc, pd, plt = self._scanpy(), self._pandas(), self._pyplot()
        self._log('开始 Marker Gene 分析：读取 04-Dimension_reduction_cluster/cluster.h5ad')
        adata = self._read_h5ad('04-Dimension_reduction_cluster/cluster.h5ad')
        out_dir = self._step_dir('marker_gene')

        cluster_key = self._cluster_key(params, adata)
        method = str(params.get('method') or params.get('rank_genes_groups_method') or 'wilcoxon')
        logfc, fdr, pct = self._marker_thresholds(params)
        only_pos = bool(params.get('only_pos', True))
        self._log(
            f'Marker 参数：cluster_key={cluster_key}, method={method}, logfc={logfc}, fdr={fdr}, pct={pct}, only_pos={only_pos}'
        )
        if hasattr(adata, 'obs') and cluster_key in adata.obs and int(adata.obs[cluster_key].dropna().nunique()) < 2:
            raise ScPipelineRunnerError('当前聚类仅包含 1 个亚群，无法执行群间 Marker 差异分析；请适当调高聚类分辨率后重试')

        self._log('执行 scanpy.tl.rank_genes_groups')
        sc.tl.rank_genes_groups(adata, cluster_key, method=method, pts=True)
        sc.pl.rank_genes_groups(adata, n_genes=25, sharey=False, show=False)
        self._save_fig(plt, out_dir / 'rank_genes_groups', width=20, height=12)
        for existing_dir in out_dir.glob('cluster*'):
            if existing_dir.is_dir():
                shutil.rmtree(existing_dir, ignore_errors=True)
        groups = adata.uns['rank_genes_groups']['names'].dtype.names
        all_diff = []
        for cluster in groups:
            self._log(f'筛选 cluster{cluster} 差异基因')
            cluster_dir = out_dir / f'cluster{cluster}'
            cluster_dir.mkdir(parents=True, exist_ok=True)
            diff = sc.get.rank_genes_groups_df(adata, group=cluster)
            lfc_mask = diff['logfoldchanges'] > logfc if only_pos else diff['logfoldchanges'].abs() > logfc
            diff = diff[lfc_mask & (diff['pvals_adj'] < fdr) & (diff['pct_nz_group'] >= pct)]
            diff.to_csv(cluster_dir / 'differentially_expressed_genes.xls', sep='\t', index=False)
            diff['cluster'] = cluster
            all_diff.append(diff)
            top_genes = list(diff['names'].head(5)) if 'names' in diff else []
            if top_genes:
                self._log(f'生成 cluster{cluster} top5 marker violin 图：{",".join(map(str, top_genes))}')
                sc.pl.rank_genes_groups_violin(adata, groups=cluster, gene_names=top_genes, jitter=0, size=0, show=False)
                self._save_fig(plt, cluster_dir / 'top_5_genes_violin', width=5, height=5)

        all_markers = pd.concat(all_diff, axis=0) if all_diff else pd.DataFrame()
        if not all_markers.empty:
            all_markers.rename(columns={'names': 'Symbol'}, inplace=True)
        all_markers.to_csv(out_dir / 'all_cluster_marker.xls', sep='\t', index=False)
        self._log(f'写出 all_cluster_marker.xls：{len(all_markers)} marker rows')
        if not all_markers.empty and 'cluster' in all_markers:
            all_markers['cluster'].value_counts().sort_index().to_csv(out_dir / 'cluster_diff_statistics.xls', sep='\t')

        self._plot_rank_genes_summary(sc, plt, adata, out_dir, min_logfoldchange=logfc, cluster_key=cluster_key)

        top_markers = (
            all_markers.groupby('cluster', observed=False).head(50).copy()
            if not all_markers.empty and 'cluster' in all_markers
            else all_markers.head(500).copy()
        )
        plt.close('all')

        result_data = {
            'message': 'Marker Gene 分析完成，已输出各 cluster 差异基因表。',
            'stats': {'method': method, 'logfc': logfc, 'fdr': fdr, 'marker_count': int(len(all_markers))},
            'images': {
                'Rank Genes': self._file_url('05-Marker_gene_analysis/rank_genes_groups.png'),
                'Dotplot': self._file_url('05-Marker_gene_analysis/dotplot_top3_marker_gene.png'),
                'Heatmap': self._file_url('05-Marker_gene_analysis/heatmap_top10_marker_gene.png'),
            },
            'tables': {'top_markers': self._table(top_markers)},
            'files': [
                self._file_item('all_cluster_marker.xls', '05-Marker_gene_analysis/all_cluster_marker.xls'),
            ],
            'logs': self._logs('marker_gene'),
        }
        return StepRunResult(result_data=result_data, result_path=str(out_dir / 'all_cluster_marker.xls'))

    @staticmethod
    def _downsample_adata_for_heatmap(adata, cluster_key: str | None, *, max_cells_per_group: int = 200):
        """Cap cells per cluster for heatmap rendering so large datasets stay fast and legible."""
        if not cluster_key or not hasattr(adata, 'obs') or cluster_key not in adata.obs:
            return adata
        import numpy as np

        rng = np.random.default_rng(0)
        selected_positions: list[int] = []
        series = adata.obs[cluster_key]
        needs_downsample = False
        for _, idx in series.groupby(series, observed=True).indices.items():
            if len(idx) > max_cells_per_group:
                needs_downsample = True
                chosen = np.sort(rng.choice(idx, size=max_cells_per_group, replace=False))
                selected_positions.extend(chosen.tolist())
            else:
                selected_positions.extend(idx.tolist())
        if not needs_downsample:
            return adata
        selected_positions.sort()
        return adata[selected_positions, :]

    def _plot_rank_genes_summary(
        self,
        sc,
        plt,
        adata,
        out_dir,
        *,
        min_logfoldchange: float,
        cluster_key: str | None = None,
    ) -> None:
        effective_min_lfc = min_logfoldchange if min_logfoldchange > 0 else None
        heatmap_adata = self._downsample_adata_for_heatmap(adata, cluster_key)
        for plot_fn, target_adata, plot_kwargs, out_name, width, height in (
            (
                sc.pl.rank_genes_groups_dotplot,
                adata,
                {
                    'n_genes': 3,
                    'values_to_plot': 'logfoldchanges',
                    'vmin': -3,
                    'vmax': 3,
                    'cmap': 'bwr',
                    'colorbar_title': 'log fold change',
                    'show': False,
                },
                'dotplot_top3_marker_gene',
                20,
                8,
            ),
            (
                sc.pl.rank_genes_groups_heatmap,
                heatmap_adata,
                {
                    'n_genes': 10,
                    'swap_axes': True,
                    'cmap': 'viridis',
                    'standard_scale': 'var',
                    'show_gene_labels': True,
                    'dendrogram': True,
                    'show': False,
                },
                'heatmap_top10_marker_gene',
                26,
                20,
            ),
        ):
            try:
                plot_fn(target_adata, min_logfoldchange=effective_min_lfc, **plot_kwargs)
            except ValueError:
                if effective_min_lfc is None:
                    raise
                self._log(f'{out_name} 在 min_logfoldchange={effective_min_lfc} 下无匹配基因，回退为不限阈值绘图')
                plot_fn(target_adata, min_logfoldchange=None, **plot_kwargs)
            self._save_fig(plt, out_dir / out_name, width=width, height=height)

    @staticmethod
    def _marker_thresholds(params: dict[str, Any]) -> tuple[float, float, float]:
        values = []
        for key, alias, default, maximum in (
            ('logfc', 'rank_genes_groups_fc', 1.0, math.inf),
            ('fdr', 'rank_genes_groups_fdr', 0.05, 1.0),
            ('pct', 'rank_genes_groups_pct', 0.25, 1.0),
        ):
            raw = params.get(key)
            if raw is None:
                raw = params.get(alias)
            try:
                value = float(default if raw is None else raw)
            except (TypeError, ValueError) as exc:
                raise ValueError(f'{key} 必须为数值') from exc
            if isinstance(raw, bool) or not math.isfinite(value) or not 0 <= value <= maximum:
                raise ValueError(f'{key} 超出允许范围')
            values.append(value)
        return tuple(values)
