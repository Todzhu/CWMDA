from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from backend.app.scPipeline.service.common import ScPipelineRunnerError, StepRunResult


class ScanpyCellAnnotationStepMixin:
    def _expected_active_cluster_key(self, params: dict[str, Any]) -> str | None:
        if params.get('cluster_key'):
            return str(params['cluster_key'])
        saved = self._saved_cluster_params({}) if hasattr(self, '_saved_cluster_params') else {}
        if params.get('cluster_method') is not None or params.get('resolution') is not None:
            selected = {**saved, **{key: value for key, value in params.items() if value is not None}}
            if hasattr(self, '_resolution_label'):
                return f"{selected.get('cluster_method', 'leiden')}_{self._resolution_label(selected.get('resolution', 0.5))}"
        return saved.get('active_cluster_key')

    def _is_annotation_result_fresh(self, annotation_result_path: Path) -> bool:
        if not annotation_result_path.exists():
            return False
        output_root = getattr(self, 'output_root', None)
        if output_root is None:
            return True
        cluster_path = Path(output_root) / '04-Dimension_reduction_cluster/cluster.h5ad'
        if cluster_path.exists():
            try:
                if annotation_result_path.stat().st_mtime_ns < cluster_path.stat().st_mtime_ns:
                    return False
            except OSError:
                return False
        return True

    def run_cell_annotation(self, params: dict[str, Any]) -> StepRunResult:
        sc, pd, plt = self._scanpy(), self._pandas(), self._pyplot()
        annotation_result_path = self._annotation_result_h5ad_path()
        annotation_action = str(params.get('annotation_action') or 'auto_annotation')
        plot_marker_expression_only = annotation_action == 'plot_marker_expression'
        manual_revision_only = annotation_action == 'manual_revision'
        reused_valid_annotation = False
        if (plot_marker_expression_only or manual_revision_only) and self._is_annotation_result_fresh(annotation_result_path):
            self._log(f'开始细胞注释：复用 06-Cell_type_annotation/result.h5ad ({annotation_action})')
            candidate_adata = self._read_h5ad('06-Cell_type_annotation/result.h5ad')
            expected_key = self._expected_active_cluster_key(params)
            if expected_key and expected_key not in candidate_adata.obs:
                self._log(
                    f'检测到聚类键已变更（期望 {expected_key}，旧注释对象中不存在），'
                    '忽略过期 result.h5ad，改为读取最新 04-Dimension_reduction_cluster/cluster.h5ad'
                )
                adata = self._read_h5ad('04-Dimension_reduction_cluster/cluster.h5ad')
            else:
                adata = candidate_adata
                reused_valid_annotation = True
        else:
            if (plot_marker_expression_only or manual_revision_only) and annotation_result_path.exists():
                self._log('检测到聚类结果已更新，忽略过期的 06-Cell_type_annotation/result.h5ad，改用最新 cluster.h5ad')
            else:
                self._log('开始细胞注释：读取 04-Dimension_reduction_cluster/cluster.h5ad')
            adata = self._read_h5ad('04-Dimension_reduction_cluster/cluster.h5ad')
        self._standardize_sample_group_obs(adata)
        sample_col = self._sample_col(adata)
        group_col = self._group_col(adata)
        out_dir = self._step_dir('cell_annotation')
        if not manual_revision_only:
            for filename in (
                'marker_expression_dotplot.png', 'marker_expression_dotplot.pdf',
                'marker_gene_selection.xls', 'marker_score_by_cluster.xls', 'marker_expression_params.json',
            ):
                (out_dir / filename).unlink(missing_ok=True)

        cluster_key = self._cluster_key(params, adata)
        organism = str(params.get('organism') or self.pipeline.species or 'human')
        tissue = str(params.get('tissue') or 'All')
        database = str(params.get('database') or 'PanglaoDB')
        celltypist_model = params.get('celltypist_model')
        annotation_dict: dict[str, str]
        manual_annotations = params.get('annotations')
        self._annotation_details = json.loads(adata.uns.get('annotation_provenance_json', '{}'))
        self._log(f'注释参数：action={annotation_action}, cluster_key={cluster_key}, organism={organism}, tissue={tissue}, database={database}')

        if plot_marker_expression_only:
            if 'cell_type' not in adata.obs:
                self._log('当前数据无 cell_type 注释，使用 cluster 作为基因表达 Dotplot 分组')
                adata.obs['cell_type'] = adata.obs[cluster_key].astype(str)
            self._log('仅运行基因表达 Dotplot：不重新执行自动注释')
            annotation_dict = {}
            grouped = adata.obs.groupby(cluster_key, observed=False)['cell_type']
            for cluster, values in grouped:
                modes = values.dropna().astype(str).mode()
                annotation_dict[str(cluster)] = str(modes.iloc[0]) if not modes.empty else str(cluster)
        elif manual_revision_only:
            if not isinstance(manual_annotations, dict) or not manual_annotations:
                raise ScPipelineRunnerError('人工注释修订缺少 annotations 映射')
            self._log('使用用户提供的人工注释映射')
            annotation_dict = {str(k): str(v) for k, v in manual_annotations.items()}
            self._annotation_details = {
                'database': 'Manual', 'method': 'manual_revision', 'organism': organism,
                'based_on_method': self._annotation_details.get('method'),
            }
        elif database == 'CellTypist':
            self._log('使用 CellTypist 自动注释')
            annotation_dict = self._annotate_celltypist(adata, organism, cluster_key, model=celltypist_model)
        else:
            self._log('使用 PanglaoDB/marker fallback 自动注释')
            annotation_dict = self._annotate_panglaodb(adata, organism, cluster_key, tissue=tissue)

        self._log(f'注释映射完成：{annotation_dict}')
        if not plot_marker_expression_only:
            adata.obs['cell_type'] = [annotation_dict.get(str(cluster), 'Unknown') for cluster in adata.obs[cluster_key]]
            adata.uns['annotation_provenance_json'] = json.dumps(self._annotation_details, ensure_ascii=False)
            self._log('生成美化版细胞类型 UMAP 图')
            self._plot_embedding(adata, 'umap', 'cell_type', out_dir / 'umap_dimplot_celltype', title='Cell type', on_data=True, width=7.2, height=5.8)
            self._plot_split_embedding(adata, 'umap', 'cell_type', group_col, out_dir / 'umap_split_group_celltype', on_data=False)
            self._plot_embedding_grid(
                adata,
                'umap',
                [cluster_key, 'cell_type'],
                out_dir / 'umap_cluster_celltype',
                titles=['Cluster', 'Cell type'],
                on_data={'cell_type', cluster_key},
                width=10.5,
                height=5.2,
            )
        marker_cell_types = self._normalize_gene_list(params.get('marker_cell_types')) if plot_marker_expression_only else []
        if plot_marker_expression_only:
            marker_selection_rows, marker_genes = self._resolve_marker_gene_selection(
                marker_cell_types,
                organism,
                adata,
                params.get('marker_cell_type_genes'),
            )
            gene_expression_genes = self._normalize_gene_list(params.get('gene_expression_genes')) + marker_genes
            gene_expression_genes = list(dict.fromkeys(gene_expression_genes))
        else:
            marker_selection_rows = []
            marker_genes = []
            gene_expression_genes = []
        gene_expression_image = None
        gene_expression_label = 'Gene expression Dotplot'
        marker_score_df = pd.DataFrame()
        available_genes_by_cell_type: dict[str, list[str]] = {}
        missing_genes = []
        if gene_expression_genes:
            source = adata.raw if adata.raw is not None else adata
            gene_lookup = {str(gene).upper(): str(gene) for gene in source.var_names}
            available_genes = []
            for gene in gene_expression_genes:
                matched_gene = gene_lookup.get(str(gene).upper())
                if matched_gene:
                    available_genes.append(matched_gene)
                else:
                    missing_genes.append(gene)
            available_genes = list(dict.fromkeys(available_genes))
            available_gene_set = set(available_genes)
            for row in marker_selection_rows:
                row_genes = []
                for gene in str(row.get('available_markers') or '').split(','):
                    gene = gene.strip()
                    if gene and gene in available_gene_set:
                        row_genes.append(gene)
                if row_genes:
                    available_genes_by_cell_type[str(row['cell_type'])] = list(dict.fromkeys(row_genes))
            # Preserve manually entered gene_expression_genes even when preset cell types are also selected.
            grouped_genes = {gene for genes in available_genes_by_cell_type.values() for gene in genes}
            extra_manual_genes = [gene for gene in available_genes if gene not in grouped_genes]
            if extra_manual_genes:
                extra_group = 'Custom' if available_genes_by_cell_type else 'Marker genes'
                available_genes_by_cell_type[extra_group] = extra_manual_genes
            if available_genes:
                self._log(f'按 cluster 生成基因表达 Dotplot：{",".join(map(str, available_genes))}')
                self._plot_marker_expression_dotplot(
                    adata,
                    available_genes_by_cell_type,
                    cluster_key,
                    out_dir / 'marker_expression_dotplot',
                    use_raw=adata.raw is not None,
                )
                gene_expression_image = '06-Cell_type_annotation/marker_expression_dotplot.png'
                if marker_selection_rows:
                    marker_score_df = self._score_marker_sets_by_cluster(
                        adata,
                        cluster_key,
                        marker_selection_rows,
                        gene_lookup,
                    )
            else:
                self._log(f'跳过基因表达图：所选基因均不在表达矩阵中 {gene_expression_genes}')
            if missing_genes:
                self._log(f'以下基因不在表达矩阵中，已跳过：{",".join(map(str, missing_genes))}')

        marker_selection_df = pd.DataFrame(marker_selection_rows)
        marker_selection_path = out_dir / 'marker_gene_selection.xls'
        marker_score_path = out_dir / 'marker_score_by_cluster.xls'
        if not marker_selection_df.empty:
            marker_selection_df.to_csv(marker_selection_path, sep='\t', index=False)
        elif marker_selection_path.exists():
            marker_selection_df = pd.read_csv(marker_selection_path, sep='\t')
        if not marker_score_df.empty:
            marker_score_df.to_csv(marker_score_path, sep='\t', index=False)
        elif marker_score_path.exists():
            marker_score_df = pd.read_csv(marker_score_path, sep='\t')
        if plot_marker_expression_only:
            self._write_marker_expression_params(
                out_dir,
                marker_selection_rows,
                available_genes_by_cell_type,
                missing_genes,
                cluster_key,
            )

        celltype_stats = (
            adata.obs.groupby(['cell_type', sample_col], observed=False)
            .size()
            .reset_index(name='number')
            .pivot(index='cell_type', columns=sample_col, values='number')
            .fillna(0)
            .astype(int)
            .reset_index()
        )
        has_completed_annotation = not plot_marker_expression_only or reused_valid_annotation
        if not plot_marker_expression_only:
            celltype_stats.to_csv(out_dir / 'celltype_statistics.xls', sep='\t', index=False)
            adata.obs.to_csv(out_dir / 'all_cells_features.xls', sep='\t')
            self._plot_celltype_proportion(adata, out_dir)
            umap_table_path = out_dir / 'data_umap.xls'
            if not manual_revision_only or not umap_table_path.exists():
                pd.DataFrame(adata.obsm['X_umap'], index=adata.obs_names, columns=['UMAP_1', 'UMAP_2']).to_csv(umap_table_path, sep='\t')

            result_path = out_dir / 'result.h5ad'
            self._log(f'写出细胞注释 AnnData: {result_path}')
            self._write_h5ad(adata, result_path)
            self._write_parameters_snapshot(params, annotation_dict)
        else:
            result_path = annotation_result_path if has_completed_annotation else None
        plt.close('all')

        images = {}
        if (out_dir / 'umap_cluster_celltype.png').exists():
            images['UMAP-all'] = self._file_url('06-Cell_type_annotation/umap_cluster_celltype.png')
        if (out_dir / 'celltype_proportion_sample.png').exists():
            images['Cell type proportion of samples'] = self._file_url('06-Cell_type_annotation/celltype_proportion_sample.png')
        if (out_dir / 'umap_split_group_celltype.png').exists():
            images['UMAP-group'] = self._file_url('06-Cell_type_annotation/umap_split_group_celltype.png')
        if gene_expression_image or (out_dir / 'marker_expression_dotplot.png').exists():
            images[gene_expression_label] = self._file_url(
                gene_expression_image or '06-Cell_type_annotation/marker_expression_dotplot.png'
            )

        tables: dict[str, Any] = {}
        if has_completed_annotation:
            annotation_rows = [
                {'Cluster': cluster, 'annotation': annotation, 'cell_type': annotation}
                for cluster, annotation in annotation_dict.items()
            ]
            tables['annotation_mapping'] = {
                'columns': ['Cluster', 'annotation', 'cell_type'],
                'data': annotation_rows,
            }
            tables['celltype_statistics'] = self._table(celltype_stats)
        if not marker_selection_df.empty:
            tables['marker_gene_selection'] = self._table(marker_selection_df)
        if not marker_score_df.empty:
            tables['marker_score_by_cluster'] = self._table(marker_score_df)
        evidence = self._annotation_details.get('evidence', [])
        if evidence:
            evidence_df = pd.DataFrame(evidence)
            tables['annotation_evidence'] = self._table(evidence_df)
            if not plot_marker_expression_only:
                evidence_df.to_csv(out_dir / 'annotation_evidence.xls', sep='\t', index=False)
        elif not plot_marker_expression_only:
            (out_dir / 'annotation_evidence.xls').unlink(missing_ok=True)

        files = []
        if (out_dir / 'celltype_statistics.xls').exists():
            files.append(self._file_item('celltype_statistics.xls', '06-Cell_type_annotation/celltype_statistics.xls'))
        if not marker_selection_df.empty:
            files.append(self._file_item('marker_gene_selection.xls', '06-Cell_type_annotation/marker_gene_selection.xls'))
        if not marker_score_df.empty:
            files.append(self._file_item('marker_score_by_cluster.xls', '06-Cell_type_annotation/marker_score_by_cluster.xls'))
        if (out_dir / 'annotation_evidence.xls').exists():
            files.append(self._file_item('annotation_evidence.xls', '06-Cell_type_annotation/annotation_evidence.xls'))

        if plot_marker_expression_only:
            message = (
                '基因表达 Dotplot 完成，未重新执行自动注释。'
                if has_completed_annotation
                else '基因表达 Dotplot 已生成；请继续执行自动注释以生成细胞类型注释结果。'
            )
        else:
            message = '细胞注释完成，已生成细胞类型结果。'
        result_data = {
            'annotation_completed': has_completed_annotation,
            'annotation_provenance': self._annotation_details,
            'message': message,
            'stats': {
                'database': self._annotation_details.get('database', database),
                'annotation_method': self._annotation_details.get('method'),
                'organism': organism,
                'cell_type_count': int(adata.obs['cell_type'].nunique()) if has_completed_annotation else 0,
                'marker_cell_type_count': len(marker_selection_rows),
                'marker_gene_count': len(marker_genes),
            },
            'images': images,
            'tables': tables,
            'files': files,
            'logs': self._logs('cell_annotation'),
        }
        return StepRunResult(
            result_data=result_data,
            result_path=str(result_path) if result_path is not None else None,
        )

    def _write_marker_expression_params(
        self,
        out_dir: Path,
        marker_selection_rows: list[dict[str, str]],
        available_genes_by_cell_type: dict[str, list[str]],
        missing_genes: list[str],
        groupby_key: str,
    ) -> None:
        payload = {
            'groupby': groupby_key,
            'marker_cell_type_genes': [
                {
                    'cell_type': str(row.get('cell_type') or ''),
                    'markers': [
                        gene.strip()
                        for gene in str(row.get('markers') or '').replace('，', ',').split(',')
                        if gene.strip()
                    ],
                    'available_markers': [
                        gene.strip()
                        for gene in str(row.get('available_markers') or '').split(',')
                        if gene.strip()
                    ],
                    'missing_markers': [
                        gene.strip()
                        for gene in str(row.get('missing_markers') or '').split(',')
                        if gene.strip()
                    ],
                }
                for row in marker_selection_rows
            ],
            'available_genes_by_cell_type': available_genes_by_cell_type,
            'missing_genes': list(dict.fromkeys(map(str, missing_genes))),
        }
        (out_dir / 'marker_expression_params.json').write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding='utf-8',
        )

    def _plot_marker_expression_dotplot(
        self,
        adata,
        genes_by_cell_type: dict[str, list[str]],
        groupby_key: str,
        path_without_suffix: Path,
        use_raw: bool = True,
    ) -> None:
        if not genes_by_cell_type or groupby_key not in adata.obs:
            return
        sc, plt = self._scanpy(), self._pyplot()
        self._apply_plot_style(plt)
        genes_by_cell_type = {
            str(cell_type): list(dict.fromkeys(map(str, genes)))
            for cell_type, genes in genes_by_cell_type.items()
            if genes
        }
        if not genes_by_cell_type:
            return
        gene_count = sum(len(genes) for genes in genes_by_cell_type.values())
        group_count = int(adata.obs[groupby_key].nunique())
        sc.pl.dotplot(
            adata,
            var_names=genes_by_cell_type,
            groupby=groupby_key,
            use_raw=use_raw and adata.raw is not None,
            standard_scale='var',
            dendrogram=False,
            show=False,
        )
        width = max(8, min(28, 2.8 + gene_count * 0.42))
        height = max(4.5, min(18, 2.2 + group_count * 0.32))
        self._save_fig(plt, path_without_suffix, width=width, height=height)

    def _plot_celltype_proportion(self, adata, out_dir: Path) -> None:
        pd, plt = self._pandas(), self._pyplot()
        self._apply_plot_style(plt)
        if 'cell_type' not in adata.obs:
            return
        sample_col = self._sample_col(adata)
        counts = (
            adata.obs.groupby([sample_col, 'cell_type'], observed=True)
            .size()
            .reset_index(name='number')
        )
        if counts.empty:
            return
        pivot = counts.pivot(index=sample_col, columns='cell_type', values='number').fillna(0)
        row_sums = pivot.sum(axis=1)
        pivot = pivot.loc[row_sums > 0]
        if pivot.empty:
            return
        proportion = pivot.div(pivot.sum(axis=1), axis=0) * 100
        proportion = proportion[proportion.sum(axis=0).sort_values(ascending=False).index]
        fig_height = max(4, 1.1 + len(proportion.index) * 0.55)
        fig, ax = plt.subplots(figsize=(9, fig_height))
        left = [0.0] * len(proportion.index)
        palette = self._category_palette(proportion.columns.tolist())
        for cell_type in proportion.columns:
            values = proportion[cell_type].tolist()
            ax.barh(
                proportion.index.astype(str),
                values,
                left=left,
                height=0.68,
                color=palette[cell_type],
                label=str(cell_type),
                edgecolor='white',
                linewidth=0.6,
            )
            left = [current + value for current, value in zip(left, values)]
        ax.set_xlim(0, 100)
        ax.set_xlabel('Percent of cells')
        ax.set_ylabel('')
        ax.set_title('Cell type proportion by sample', loc='left')
        ax.grid(False)
        ax.set_axisbelow(True)
        ax.legend(title='Cell type', bbox_to_anchor=(1.02, 1), loc='upper left', frameon=False)
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.invert_yaxis()
        self._save_fig(plt, out_dir / 'celltype_proportion_sample', width=9, height=fig_height)
