from __future__ import annotations

import gc
import json
import re
from pathlib import Path
from typing import Any

from backend.app.scPipeline.service.common import ScPipelineRunnerError, StepRunResult


class ScanpyClusterStepMixin:
    def run_cluster(self, params: dict[str, Any]) -> StepRunResult:
        sc, plt = self._scanpy(), self._pyplot()
        out_dir = self._step_dir('cluster')

        compute_tsne = params.get('compute_tsne', True)
        if not isinstance(compute_tsne, bool):
            raise ScPipelineRunnerError('compute_tsne 必须为布尔值')
        regress_out = params.get('regress_out', False)
        if not isinstance(regress_out, bool):
            raise ScPipelineRunnerError('regress_out 必须为布尔值')
        method = str(params.get('cluster_method') or 'leiden')
        requested_n_pcs = int(params.get('n_pcs', 20))
        requested_n_neighbors = int(params.get('n_neighbors', 20))
        n_hvg = int(params.get('n_hvg') or params.get('n_top_genes') or 2000)
        resolution = round(float(params.get('resolution', 0.5)), 4)
        if resolution <= 0:
            raise ScPipelineRunnerError('resolution 必须 > 0')
        batch_effect = self._normalize_batch_effect(params.get('batch_effect') or params.get('remove_batch') or 'none')
        input_path = self.output_root / '03-Cell_filter/filtered.h5ad'
        input_stat = input_path.stat()
        input_fingerprint = {'path': str(input_path.resolve()), 'size': input_stat.st_size, 'mtime_ns': input_stat.st_mtime_ns}
        cluster_params: dict[str, Any] = {
            'input_fingerprint': input_fingerprint,
            'embedding_version': 2,
            'cluster_method': method,
            'n_pcs': requested_n_pcs,
            'n_neighbors': requested_n_neighbors,
            'n_hvg': n_hvg,
            'resolution': resolution,
            'batch_effect': batch_effect,
            'compute_tsne': compute_tsne,
            'regress_out': regress_out,
        }
        self._log(
            f'聚类参数：method={method}, n_pcs={requested_n_pcs}, '
            f'n_neighbors={requested_n_neighbors}, n_hvg={n_hvg}, resolution={resolution}, '
            f'batch_effect={batch_effect}, regress_out={regress_out}'
        )

        reused_embedding = False
        cluster_path = out_dir / 'cluster.h5ad'
        params_path = out_dir / 'cluster_params.json'
        saved_params: dict[str, Any] = {}
        if params_path.exists():
            try:
                loaded = json.loads(params_path.read_text(encoding='utf-8'))
                if isinstance(loaded, dict):
                    saved_params = loaded
            except Exception:
                saved_params = {}
        embedding_keys = ('n_pcs', 'n_neighbors', 'n_hvg', 'batch_effect', 'compute_tsne', 'regress_out', 'input_fingerprint', 'embedding_version')
        if (
            cluster_path.exists()
            and saved_params
            and all(saved_params.get(k) == cluster_params[k] for k in embedding_keys)
        ):
            try:
                cached_adata = self._read_h5ad('04-Dimension_reduction_cluster/cluster.h5ad')
                if 'X_umap' in cached_adata.obsm and 'X_pca' in cached_adata.obsm:
                    adata = cached_adata
                    n_comps = int(saved_params.get('pca_components') or requested_n_pcs)
                    n_pcs = int(saved_params.get('effective_n_pcs') or requested_n_pcs)
                    n_neighbors = int(saved_params.get('effective_n_neighbors') or requested_n_neighbors)
                    tsne_perplexity = saved_params.get('tsne_perplexity')
                    estimated_regression_memory = int(saved_params.get('estimated_regression_memory_bytes') or 0)
                    reused_embedding = True
                    self._log('降维与邻域图参数未改变，直接复用 cluster.h5ad 执行新分辨率聚类')
            except Exception:
                reused_embedding = False

        if not reused_embedding:
            self._log('开始降维聚类：读取 03-Cell_filter/filtered.h5ad')
            adata = self._read_h5ad('03-Cell_filter/filtered.h5ad')

        self._standardize_sample_group_obs(adata)
        sample_col = self._sample_col(adata)
        group_col = self._group_col(adata)
        if adata.n_obs < 4 or adata.n_vars < 3:
            raise ScPipelineRunnerError(
                f'过滤后数据不足以降维聚类：{adata.n_obs} cells, {adata.n_vars} genes；至少需要 4 个细胞和 3 个基因。'
            )

        if not reused_embedding:
            self._log('执行 normalize_total (target_sum=1e4) 和 log1p 标准化')
            adata.layers['counts'] = adata.X.copy()
            sc.pp.normalize_total(adata, target_sum=1e4)
            sc.pp.log1p(adata)
            # Keep adata.X as full-gene log1p normalized expression and layers['counts'] as raw counts
            # (avoid duplicating 2 extra full-gene matrices in layers['normalized'] and adata.raw).
            adata.layers.pop('normalized', None)
            if getattr(adata, 'raw', None) is not None:
                adata.raw = None

            use_batch_hvg = (
                batch_effect != 'none'
                and sample_col in adata.obs
                and int(adata.obs[sample_col].nunique()) > 1
            )
            hvg_batch_kwargs: dict[str, Any] = {'batch_key': sample_col} if use_batch_hvg else {}
            self._log(
                f'筛选高变基因：n_top_genes={n_hvg}'
                + (f', batch_key={sample_col}' if use_batch_hvg else '')
            )
            try:
                sc.pp.highly_variable_genes(
                    adata, flavor='seurat_v3', layer='counts', n_top_genes=n_hvg, **hvg_batch_kwargs,
                )
            except Exception as exc:
                self._log(f'seurat_v3 高变基因筛选失败，回退到默认方法：{exc}')
                sc.pp.highly_variable_genes(
                    adata, min_mean=0.0125, max_mean=3, min_disp=0.5, n_top_genes=n_hvg, **hvg_batch_kwargs,
                )
            sc.pl.highly_variable_genes(adata, show=False)
            self._save_fig(plt, out_dir / 'highly_variable_genes', width=16, height=8)

            hvg_mask = adata.var['highly_variable']
            adata_hvg = self._build_hvg_subset(adata, hvg_mask, regress_out=regress_out)
            if adata_hvg.n_vars == 0:
                raise ScPipelineRunnerError('未筛选到高变基因，无法执行降维聚类')
            n_comps, n_pcs, n_neighbors, tsne_perplexity = self._cluster_dimensions(
                adata_hvg.n_obs, adata_hvg.n_vars, requested_n_pcs, requested_n_neighbors,
            )
            self._log(
                f'实际降维参数：PCA={n_comps}, n_pcs={n_pcs}（请求 {requested_n_pcs}）, '
                f'n_neighbors={n_neighbors}（请求 {requested_n_neighbors}）'
            )
            self._log(f'高变基因子集用于降维：{adata_hvg.n_obs} cells, {adata_hvg.n_vars} HVGs；原始对象保留 {adata.n_vars} genes')
            if regress_out:
                estimated_regression_memory = self._check_regression_memory(adata_hvg.n_obs, adata_hvg.n_vars)
                sc.pp.regress_out(adata_hvg, ['total_counts', 'pct_counts_mt'])
            else:
                estimated_regression_memory = 0
            sc.pp.scale(adata_hvg, max_value=10)
            self._log('在 HVG 子集上执行 PCA，并写回全基因 AnnData')
            sc.tl.pca(adata_hvg, n_comps=n_comps, svd_solver='arpack', random_state=0)
            adata.obsm['X_pca'] = adata_hvg.obsm['X_pca'].copy()
            adata.uns['pca'] = adata_hvg.uns['pca'].copy()
            adata.uns['pca']['hvg_gene_names'] = adata_hvg.var_names.to_list()
            del adata_hvg
            gc.collect()
            self._log('生成美化版 PCA sample/group 图')
            self._plot_embedding(adata, 'pca', sample_col, out_dir / 'pca_sample', title='Sample', width=7.2, height=5.6)
            self._plot_embedding(adata, 'pca', group_col, out_dir / 'pca_group', title='Group', width=7.2, height=5.6)
            sc.pl.pca_variance_ratio(adata, log=True, show=False)
            self._save_fig(plt, out_dir / 'pca_variance_ratio')

            self._log('构建邻域图并计算 UMAP / t-SNE')
            if batch_effect in {'bbknn', 'harmony'}:
                self._log(f'执行批次效应校正：{batch_effect}')
                self._apply_batch_effect(adata, batch_effect, n_pcs=n_pcs, n_neighbors=n_neighbors)
            else:
                sc.pp.neighbors(adata, n_neighbors=n_neighbors, n_pcs=n_pcs, use_rep='X_pca')
            sc.tl.umap(adata)
            if compute_tsne:
                self._log(f'计算 t-SNE：perplexity={tsne_perplexity:g}')
                tsne_kwargs: dict[str, Any] = {'n_pcs': n_pcs, 'perplexity': tsne_perplexity, 'random_state': 0}
                if batch_effect == 'harmony' and 'X_pca_harmony' in adata.obsm:
                    tsne_kwargs['use_rep'] = 'X_pca_harmony'
                sc.tl.tsne(adata, **tsne_kwargs)
            else:
                self._log('按确认参数跳过 t-SNE，保留 PCA、UMAP 和聚类结果。')
                adata.obsm.pop('X_tsne', None)
                adata.uns.pop('tsne', None)
                for basename in ('tsne_dimplot', 'tsne_sample_dimplot', 'tsne_group_dimplot'):
                    for suffix in ('.png', '.pdf'):
                        (out_dir / f'{basename}{suffix}').unlink(missing_ok=True)

        cluster_params.update({
            'pca_components': n_comps,
            'effective_n_pcs': n_pcs,
            'effective_n_neighbors': n_neighbors,
            'tsne_perplexity': tsne_perplexity if compute_tsne else None,
            'estimated_regression_memory_bytes': estimated_regression_memory,
        })

        for col in list(adata.obs.columns):
            if col.startswith(('leiden_', 'louvain_', 'resolution.')):
                del adata.obs[col]
        cluster_key = f'{method}_{self._resolution_label(resolution)}'
        resolution_key = self._resolution_obs_key(resolution)
        if method == 'leiden':
            sc.tl.leiden(adata, resolution=resolution, key_added=cluster_key, random_state=0)
        else:
            sc.tl.louvain(adata, resolution=resolution, key_added=cluster_key, random_state=0)
        adata.obs[resolution_key] = adata.obs[cluster_key]
        adata.uns['active_cluster_key'] = cluster_key
        cluster_params['active_cluster_key'] = cluster_key
        cluster_count = int(adata.obs[cluster_key].nunique())
        self._log(f'聚类完成：cluster_key={cluster_key}, resolution_key={resolution_key}, cluster_count={cluster_count}')

        self._log('生成美化版 UMAP、t-SNE 聚类、sample、group 和 QC 指标图')
        self._plot_embedding(adata, 'umap', cluster_key, out_dir / 'umap_dimplot', title='Cluster', on_data=True, width=6.5, height=5.6)
        if not reused_embedding:
            self._plot_embedding(adata, 'umap', sample_col, out_dir / 'umap_sample', title='Sample', width=7.2, height=5.6)
            self._plot_embedding(adata, 'umap', group_col, out_dir / 'umap_group_dimplot', title='Group', width=7.2, height=5.6)
        self._plot_split_embedding(adata, 'umap', cluster_key, group_col, out_dir / 'umap_group_split_cluster', on_data=True)
        if compute_tsne:
            self._plot_embedding(adata, 'tsne', cluster_key, out_dir / 'tsne_dimplot', title='Cluster', on_data=True, width=6.5, height=5.6)
            if not reused_embedding:
                self._plot_embedding(adata, 'tsne', sample_col, out_dir / 'tsne_sample_dimplot', title='Sample', width=7.2, height=5.6)
                self._plot_embedding(adata, 'tsne', group_col, out_dir / 'tsne_group_dimplot', title='Group', width=7.2, height=5.6)
        self._plot_embedding_grid(
            adata,
            'umap',
            [cluster_key, 'total_counts', 'n_genes_by_counts', 'total_counts_mt'],
            out_dir / 'cluster_total_counts_n_genes_by_counts',
            titles=['Cluster', 'Total counts', 'Detected genes', 'Mito counts'],
            width=9,
            height=8,
        )
        adata.obs.to_csv(out_dir / 'all_cells_features.xls', sep='\t')
        cluster_stats = (
            adata.obs.groupby([cluster_key, sample_col], observed=False)
            .size()
            .reset_index(name='number')
            .pivot(index=cluster_key, columns=sample_col, values='number')
            .fillna(0)
            .astype(int)
            .reset_index()
        )
        cluster_stats.rename(columns={cluster_key: 'Cluster'}, inplace=True)
        cluster_stats['Total'] = cluster_stats.drop(columns=['Cluster']).sum(axis=1)
        cluster_stats.to_csv(out_dir / 'cluster_cells_statistics.xls', sep='\t', index=False)
        self._log('写出 cluster_cells_statistics.xls 和 all_cells_features.xls')
        for suffix in ('.png', '.pdf'):
            (out_dir / f'cluster_correlation{suffix}').unlink(missing_ok=True)
        try:
            sc.pl.correlation_matrix(adata, cluster_key, show=False)
            self._save_fig(plt, out_dir / 'cluster_correlation', width=5, height=5)
        except Exception:
            plt.close('all')

        self._log(f'写出聚类 AnnData: {cluster_path}')
        self._write_h5ad(adata, cluster_path)
        self._write_json(out_dir / 'cluster_params.json', cluster_params)
        plt.close('all')

        result_data = {
            'message': '降维聚类完成，已生成 UMAP、PCA 和 cluster 统计结果。'
                       + ('已生成 t-SNE。' if compute_tsne else '已按参数跳过 t-SNE。'),
            'stats': {
                'cluster_method': method,
                'n_pcs': n_pcs,
                'requested_n_pcs': requested_n_pcs,
                'pca_components': n_comps,
                'n_neighbors': n_neighbors,
                'requested_n_neighbors': requested_n_neighbors,
                'compute_tsne': compute_tsne,
                'regress_out': regress_out,
                'tsne_perplexity': tsne_perplexity if compute_tsne else None,
                'estimated_regression_memory_bytes': estimated_regression_memory,
                'n_hvg': n_hvg,
                'resolution': resolution,
                'cluster_count': cluster_count,
                'gene_count': int(adata.n_vars),
                'hvg_count': int(adata.var['highly_variable'].sum()) if 'highly_variable' in adata.var else 0,
            },
            'images': {
                'UMAP': self._file_url('04-Dimension_reduction_cluster/umap_dimplot.png'),
                'UMAP Sample': self._file_url('04-Dimension_reduction_cluster/umap_sample.png'),
                'Gene Counts': self._file_url('04-Dimension_reduction_cluster/cluster_total_counts_n_genes_by_counts.png'),
                'PCA': self._file_url('04-Dimension_reduction_cluster/pca_variance_ratio.png'),
            },
            'tables': {
                'cluster_cells_statistics': self._table(cluster_stats),
            },
            'files': [
                self._file_item('cluster_cells_statistics.xls', '04-Dimension_reduction_cluster/cluster_cells_statistics.xls'),
            ],
            'logs': self._logs('cluster'),
        }
        if (out_dir / 'cluster_correlation.png').exists():
            result_data['images']['Cluster Correlation'] = self._file_url('04-Dimension_reduction_cluster/cluster_correlation.png')
        if compute_tsne and (out_dir / 'tsne_dimplot.png').exists():
            result_data['images']['TSNE'] = self._file_url('04-Dimension_reduction_cluster/tsne_dimplot.png')
        if (out_dir / 'umap_group_split_cluster.png').exists():
            result_data['images']['UMAP Group Cluster'] = self._file_url('04-Dimension_reduction_cluster/umap_group_split_cluster.png')
        return StepRunResult(result_data=result_data, result_path=str(cluster_path))

    @staticmethod
    def _build_hvg_subset(adata, hvg_mask, *, regress_out: bool):
        """Build a lightweight HVG subset without copying raw counts layers or unused metadata."""
        try:
            from anndata import AnnData

            if isinstance(adata, AnnData):
                obs_cols = [col for col in ('total_counts', 'pct_counts_mt') if regress_out and col in adata.obs]
                hvg_view = adata[:, hvg_mask]
                return AnnData(
                    X=hvg_view.X.copy(),
                    obs=adata.obs[obs_cols].copy(),
                    var=hvg_view.var[[]].copy(),
                )
        except ModuleNotFoundError:
            pass
        subset = adata[:, hvg_mask].copy()
        if hasattr(subset, 'layers') and isinstance(subset.layers, dict):
            subset.layers.clear()
        return subset

    @staticmethod
    def _cluster_dimensions(n_obs: int, n_hvg: int, n_pcs: int, n_neighbors: int) -> tuple[int, int, int, float]:
        if n_obs < 4 or n_hvg < 3:
            raise ScPipelineRunnerError(
                f'降维聚类至少需要 4 个细胞和 3 个高变基因；当前为 {n_obs} cells, {n_hvg} HVGs。'
            )
        if n_pcs < 1 or n_neighbors < 2:
            raise ScPipelineRunnerError('n_pcs 必须 >= 1，n_neighbors 必须 >= 2')
        n_comps = min(max(50, n_pcs), min(n_obs, n_hvg) - 1)
        effective_n_pcs = min(n_pcs, n_comps)
        effective_n_neighbors = min(n_neighbors, n_obs - 1)
        perplexity = 30.0 if n_obs > 30 else max(1.0, (n_obs - 1) / 3)
        return n_comps, effective_n_pcs, effective_n_neighbors, perplexity

    @staticmethod
    def _available_memory_bytes() -> int | None:
        try:
            memory_info = Path('/proc/meminfo').read_text(encoding='ascii')
        except OSError:
            return None
        match = re.search(r'^MemAvailable:\s+(\d+)\s+kB$', memory_info, re.MULTILINE)
        return int(match.group(1)) * 1024 if match else None

    def _check_regression_memory(self, n_obs: int, n_hvg: int) -> int:
        # regress_out densifies HVGs; allow three float64 matrices as a conservative preflight estimate.
        estimated_bytes = 24 * n_obs * n_hvg
        available_bytes = self._available_memory_bytes()
        self._log(f'HVG 回归内存保守估计：{estimated_bytes / 1024**3:.2f} GiB（{n_obs} cells × {n_hvg} HVGs）')
        if available_bytes is not None and estimated_bytes > available_bytes:
            raise ScPipelineRunnerError(
                f'HVG 回归预估至少需要 {estimated_bytes / 1024**3:.2f} GiB，当前可用内存为 '
                f'{available_bytes / 1024**3:.2f} GiB。请减少 HVG 数或使用内存充足的执行环境。'
            )
        return estimated_bytes

    def _saved_cluster_params(self, fallback_params: dict[str, Any]) -> dict[str, Any]:
        params_path = self.output_root / '04-Dimension_reduction_cluster/cluster_params.json'
        if not params_path.exists():
            return fallback_params
        try:
            saved_params = json.loads(params_path.read_text(encoding='utf-8'))
        except Exception:
            return fallback_params
        if not isinstance(saved_params, dict):
            return fallback_params
        restored = dict(fallback_params)
        restored.update(saved_params)
        self._log(f'已从 cluster_params.json 恢复聚类参数：{saved_params}')
        return restored

    @staticmethod
    def _write_json(path: Path, payload: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')

    def _resolution_obs_key(self, resolution: float) -> str:
        return f'resolution.{self._resolution_label(resolution)}'

    @staticmethod
    def _orient_harmony_embedding(corrected: Any, n_obs: int) -> Any:
        import numpy as np

        embedding = np.asarray(corrected)
        if embedding.ndim != 2:
            raise ScPipelineRunnerError(
                f'Harmony 返回矩阵必须是二维数组，实际维度为 {embedding.ndim}，形状为 {embedding.shape}'
            )
        if embedding.shape[0] == n_obs:
            return embedding
        if embedding.shape[1] == n_obs:
            return embedding.T
        raise ScPipelineRunnerError(
            f'Harmony 返回矩阵形状 {embedding.shape} 与细胞数 {n_obs} 不匹配'
        )

    def _apply_batch_effect(self, adata, method: str, n_pcs: int, n_neighbors: int) -> None:
        try:
            sc = self._scanpy()
            sample_col = self._sample_col(adata)
            if sample_col not in adata.obs or adata.obs[sample_col].nunique() < 2:
                self._log(f'跳过 {method} 批次校正：少于 2 个 sample')
                sc.pp.neighbors(adata, n_neighbors=n_neighbors, n_pcs=n_pcs, use_rep='X_pca')
                return

            if method == 'bbknn':
                import scanpy.external as sce

                batch_counts = adata.obs[sample_col].value_counts()
                neighbors_within_batch = max(
                    1,
                    min(
                        max(1, n_neighbors // max(1, int(batch_counts.size))),
                        max(1, int(batch_counts.min()) - 1),
                    ),
                )
                sce.pp.bbknn(
                    adata,
                    batch_key=sample_col,
                    n_pcs=n_pcs,
                    neighbors_within_batch=neighbors_within_batch,
                )
            elif method == 'harmony':
                import harmonypy

                pca_input = adata.obsm['X_pca'][:, :n_pcs].astype('float64')
                harmony_result = harmonypy.run_harmony(
                    pca_input,
                    adata.obs,
                    sample_col,
                    random_state=0,
                )
                harmony_embedding = self._orient_harmony_embedding(
                    harmony_result.Z_corr,
                    n_obs=adata.n_obs,
                )
                adata.obsm['X_pca_harmony'] = harmony_embedding
                self._log(
                    f'Harmony 校正矩阵已写入 X_pca_harmony：shape={harmony_embedding.shape}'
                )
                sc.pp.neighbors(
                    adata,
                    use_rep='X_pca_harmony',
                    metric='cosine',
                    n_neighbors=n_neighbors,
                    n_pcs=min(n_pcs, harmony_embedding.shape[1]),
                )
        except Exception as exc:
            raise ScPipelineRunnerError(f'批次校正 {method} 执行失败: {exc}') from exc

    @staticmethod
    def _normalize_batch_effect(value: Any) -> str:
        normalized = str(value or 'none').lower().replace('*', '').strip()
        if normalized in {'no', 'none', 'false', '0'}:
            return 'none'
        if normalized in {'bbknn', 'harmony'}:
            return normalized
