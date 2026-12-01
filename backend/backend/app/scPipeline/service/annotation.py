from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.app.scPipeline.service.common import BASE_PATH, ScPipelineRunnerError


def _resource_root() -> Path:
    return BASE_PATH / 'app' / 'scPipeline' / 'resources'


def list_celltypist_models() -> list[dict[str, str]]:
    """Return all server-registered CellTypist models."""
    registry = json.loads((_resource_root() / 'annotation_models.json').read_text(encoding='utf-8'))
    return [
        {
            'id': model_id,
            'organism': str(entry.get('organism', '')),
            'filename': str(entry.get('filename', model_id)),
            'version': str(entry.get('version', '')),
            'source': str(entry.get('source', '')),
        }
        for model_id, entry in registry.items()
    ]


def resolve_celltypist_model(model: str | None, organism: str | None = None) -> tuple[str, dict[str, str]]:
    """Only server-registered model IDs may reach CellTypist's pickle loader."""
    registry = json.loads((_resource_root() / 'annotation_models.json').read_text(encoding='utf-8'))
    selected = model or ('Adult_Mouse_Gut.pkl' if organism == 'mouse' else 'Immune_All_High.pkl')
    if selected not in registry:
        raise ValueError('CellTypist 模型必须选择服务端登记的模型 ID')
    entry = registry[selected]
    if organism is not None and entry['organism'] != organism:
        raise ValueError(f'CellTypist 模型 {selected} 不适用于 {organism}')
    return selected, entry


class CellAnnotationMixin:
    @staticmethod
    def load_marker_dict(organism: str | None = None) -> list[dict[str, Any]]:
        marker_path = _resource_root() / 'marker_dict.txt'
        if not marker_path.exists():
            raise ScPipelineRunnerError(f'未找到 marker 配置文件: {marker_path}')

        organism_filter = str(organism or '').strip().lower()
        rows: list[dict[str, Any]] = []
        with marker_path.open(newline='', encoding='utf-8') as handle:
            reader = csv.DictReader(handle, delimiter='\t')
            for row in reader:
                row_organism = str(row.get('organism') or '').strip()
                if organism_filter and row_organism.lower() != organism_filter:
                    continue
                markers = [
                    marker.strip()
                    for marker in str(row.get('markers') or '').replace('，', ',').split(',')
                    if marker.strip()
                ]
                rows.append(
                    {
                        'cell_type': str(row.get('cell_type') or '').strip(),
                        'organism': row_organism,
                        'markers': markers,
                    }
                )
        return rows

    @staticmethod
    def _cluster_pseudobulk_means(source, cluster_series, genes: list[str] | None = None):
        import numpy as np
        import pandas as pd

        clusters = sorted(cluster_series.astype(str).unique().tolist())
        if genes is None:
            view = source
            gene_names = [str(g) for g in source.var_names]
        else:
            view = source[:, genes]
            gene_names = list(genes)
        rows = []
        cluster_str = cluster_series.astype(str)
        for cluster in clusters:
            mask = (cluster_str == cluster).values
            mean_vec = np.asarray(view[mask, :].X.mean(axis=0), dtype=float).ravel()
            rows.append(mean_vec)
        return pd.DataFrame(rows, index=clusters, columns=gene_names)

    @staticmethod
    def _cluster_specificity_matrix(cluster_means):
        """Contrast each cluster against the mean of all other clusters when >= 2 clusters exist."""
        if len(cluster_means) < 2:
            return cluster_means.copy()
        total = cluster_means.sum(axis=0)
        other_mean = (total - cluster_means) / (len(cluster_means) - 1)
        return cluster_means - other_mean

    def _annotate_panglaodb(self, adata, organism: str, cluster_key: str, tissue: str = 'All') -> dict[str, str]:
        try:
            import decoupler as dc
            import pandas as pd

            markers = dc.op.resource(name='PanglaoDB', organism=organism)
            for column in (organism, 'canonical_marker'):
                if column in markers:
                    markers = markers[markers[column].astype(str).str.lower() == 'true']
            if tissue and tissue.strip().lower() != 'all' and 'organ' in markers.columns:
                markers = markers[markers['organ'].astype(str).str.lower() == tissue.strip().lower()]
            source = adata.raw if adata.raw is not None else adata
            net = markers[['cell_type', 'genesymbol']].rename(columns={'cell_type': 'source', 'genesymbol': 'target'})
            gene_lookup = {str(gene).upper(): str(gene) for gene in source.var_names}
            net['target'] = net['target'].astype(str).str.upper().map(gene_lookup)
            net = net.dropna().drop_duplicates().sort_values(['source', 'target'])
            # ULM requires >= tmin targets and strictly fewer targets than total background features.
            counts = net.groupby('source')['target'].transform('size')
            net = net[(counts >= 3) & (counts < source.n_vars)]
            if net.empty:
                raise ScPipelineRunnerError('PanglaoDB 在当前物种、组织及表达矩阵中没有匹配 marker')

            cluster_means = self._cluster_pseudobulk_means(source, adata.obs[cluster_key])
            contrast = self._cluster_specificity_matrix(cluster_means)
            sources = sorted(net['source'].unique().tolist())
            scores = pd.DataFrame(0.0, index=contrast.index, columns=sources)
            pvals = pd.DataFrame(1.0, index=contrast.index, columns=sources)

            valid_rows = contrast.index[contrast.std(axis=1) > 0]
            if len(valid_rows) > 0:
                est, padj = dc.mt.ulm(contrast.loc[valid_rows], net, tmin=3, empty=False, verbose=False)
                scores.loc[est.index, est.columns] = est.fillna(0.0)
                pvals.loc[padj.index, padj.columns] = padj.fillna(1.0)

            marker_sets = net.groupby('source')['target'].apply(list).to_dict()
            annotations, evidence = self._assign_annotation_scores(
                adata, cluster_key, scores, marker_sets, pvals=pvals, max_padj=0.05,
            )
            self._annotation_details = {
                'database': 'PanglaoDB', 'method': 'decoupler.mt.ulm',
                'software_version': dc.__version__, 'organism': organism, 'tissue': tissue,
                'resource_version': 'sha256:' + hashlib.sha256(net.to_csv(index=False).encode()).hexdigest(),
                'retrieved_at': datetime.now(timezone.utc).isoformat(),
                'score_metric': 'ulm_t_statistic', 'max_padj': 0.05, 'evidence': evidence,
            }
            return annotations
        except Exception as exc:
            if hasattr(self, '_log'):
                self._log(f'decoupler PanglaoDB 注释异常 ({exc})，切换至本地 marker_dict 备用注释')
            annotations = self._annotate_by_marker_dict(adata, organism, cluster_key)
            self._annotation_details.update({'requested_database': 'PanglaoDB', 'fallback_reason': str(exc)})
            return annotations

    def _annotate_by_marker_dict(self, adata, organism: str, cluster_key: str) -> dict[str, str]:
        pd = self._pandas()
        marker_path = _resource_root() / 'marker_dict.txt'
        if not marker_path.exists():
            raise ScPipelineRunnerError('decoupler 当前版本不兼容，且未找到 marker_dict.txt 用于备用注释')

        marker_df = pd.read_csv(marker_path, sep='\t')
        marker_df = marker_df[marker_df['organism'].astype(str).str.lower() == organism.lower()]
        if marker_df.empty:
            raise ScPipelineRunnerError(f'未找到 {organism} 的 marker 配置')

        source = adata.raw if adata.raw is not None else adata
        gene_names = list(source.var_names)
        gene_lookup = {str(gene).upper(): str(gene) for gene in gene_names}
        marker_sets: dict[str, list[str]] = {}
        matched_genes_ordered: list[str] = []
        for _, row in marker_df.iterrows():
            genes = []
            for gene in str(row['markers']).split(','):
                matched = gene_lookup.get(gene.strip().upper())
                if matched and matched not in genes:
                    genes.append(matched)
                    if matched not in matched_genes_ordered:
                        matched_genes_ordered.append(matched)
            if genes:
                marker_sets[str(row['cell_type'])] = genes

        clusters = sorted(map(str, adata.obs[cluster_key].drop_duplicates().tolist()))
        if matched_genes_ordered:
            cluster_means = self._cluster_pseudobulk_means(source, adata.obs[cluster_key], genes=matched_genes_ordered)
            scoring_matrix = self._cluster_specificity_matrix(cluster_means)
            scores = {
                cluster: {
                    cell_type: float(scoring_matrix.loc[cluster, genes].mean())
                    for cell_type, genes in marker_sets.items()
                }
                for cluster in clusters
            }
        else:
            scores = {cluster: {} for cluster in clusters}

        score_metric = 'mean_cluster_logfc' if len(clusters) >= 2 else 'mean_log_expression'
        annotations, evidence = self._assign_annotation_scores(
            adata, cluster_key, pd.DataFrame.from_dict(scores, orient='index'), marker_sets,
        )
        self._annotation_details = {
            'database': 'marker_dict', 'method': 'marker_cluster_specificity' if len(clusters) >= 2 else 'marker_mean_expression',
            'organism': organism,
            'resource_version': 'sha256:' + hashlib.sha256(marker_path.read_bytes()).hexdigest(),
            'score_metric': score_metric, 'evidence': evidence,
        }
        return annotations

    @staticmethod
    def _assign_annotation_scores(adata, cluster_key, scores, marker_sets, *, pvals=None, max_padj: float = 0.05):
        """Keep the score interpretable; missing, zero, non-significant or tied evidence stays Unknown."""
        import math
        import numpy as np

        source = adata.raw if adata.raw is not None else adata
        annotations, evidence = {}, []
        for cluster in sorted(adata.obs[cluster_key].astype(str).unique()):
            candidates = scores.loc[cluster].dropna().sort_values(ascending=False) if cluster in scores.index else []
            candidate = str(candidates.index[0]) if len(candidates) else None
            score = float(candidates.iloc[0]) if len(candidates) else None
            second_score = float(candidates.iloc[1]) if len(candidates) > 1 else None
            padj = None
            if pvals is not None and candidate is not None and cluster in pvals.index and candidate in pvals.columns:
                raw_padj = float(pvals.loc[cluster, candidate])
                padj = raw_padj if math.isfinite(raw_padj) else None
            genes = marker_sets.get(candidate, [])
            cells = (adata.obs[cluster_key].astype(str) == cluster).values
            expressed = int((np.asarray(source[cells, genes].X.mean(axis=0)).ravel() > 0).sum()) if genes else 0
            significant = True if pvals is None else (padj is not None and padj < max_padj)
            supported = score is not None and math.isfinite(score) and score > 0 and expressed > 0 and significant
            tied = second_score is not None and math.isclose(score, second_score, rel_tol=1e-9, abs_tol=1e-12)
            annotations[cluster] = candidate if supported and not tied else 'Unknown'
            item = {
                'cluster': cluster, 'cell_type': annotations[cluster], 'candidate': candidate,
                'score': score, 'second_score': second_score,
                'score_gap': score - second_score if second_score is not None else None,
                'matched_marker_count': len(genes), 'expressed_marker_count': expressed,
            }
            if pvals is not None:
                item['padj'] = padj
            evidence.append(item)
        return annotations, evidence

    def _resolve_marker_gene_selection(
        self,
        selected_cell_types: list[str],
        organism: str,
        adata,
        custom_marker_rows: Any = None,
    ) -> tuple[list[dict[str, str]], list[str]]:
        custom_marker_sets = self._normalize_marker_cell_type_genes(custom_marker_rows)
        if not selected_cell_types and not custom_marker_sets:
            return [], []

        source = adata.raw if adata.raw is not None else adata
        gene_lookup = {str(gene).upper(): str(gene) for gene in source.var_names}
        if custom_marker_sets:
            marker_rows = custom_marker_sets
        else:
            selected_lookup = {cell_type.lower() for cell_type in selected_cell_types}
            marker_rows = [
                row
                for row in self.load_marker_dict(organism)
                if str(row['cell_type']).lower() in selected_lookup
            ]

        selection_rows: list[dict[str, str]] = []
        selected_genes: list[str] = []
        for row in marker_rows:
            markers = [str(marker) for marker in row['markers']]
            available = []
            missing = []
            for marker in markers:
                matched_gene = gene_lookup.get(marker.upper())
                if matched_gene:
                    available.append(matched_gene)
                    selected_genes.append(matched_gene)
                else:
                    missing.append(marker)
            selection_rows.append(
                {
                    'cell_type': str(row['cell_type']),
                    'markers': ','.join(markers),
                    'available_markers': ','.join(list(dict.fromkeys(available))),
                    'missing_markers': ','.join(list(dict.fromkeys(missing))),
                }
            )
        if not custom_marker_sets and len(marker_rows) != len(selected_cell_types):
            found = {str(row['cell_type']).lower() for row in marker_rows}
            for cell_type in selected_cell_types:
                if cell_type.lower() not in found:
                    selection_rows.append(
                        {
                            'cell_type': cell_type,
                            'markers': '',
                            'available_markers': '',
                            'missing_markers': '',
                        }
                    )
        return selection_rows, list(dict.fromkeys(selected_genes))

    @staticmethod
    def _normalize_marker_cell_type_genes(value: Any) -> list[dict[str, Any]]:
        if not isinstance(value, list):
            return []

        rows: list[dict[str, Any]] = []
        for index, item in enumerate(value):
            if not isinstance(item, dict):
                continue
            cell_type = str(item.get('cell_type') or item.get('cellType') or f'Marker_{index + 1}').strip()
            markers = item.get('markers') or item.get('genes') or ''
            if isinstance(markers, list):
                marker_list = [str(marker).strip() for marker in markers if str(marker).strip()]
            else:
                marker_list = [
                    marker.strip()
                    for marker in str(markers).replace('，', ',').replace('\n', ',').split(',')
                    if marker.strip()
                ]
            if cell_type and marker_list:
                rows.append({'cell_type': cell_type, 'markers': list(dict.fromkeys(marker_list))})
        return rows

    def _score_marker_sets_by_cluster(
        self,
        adata,
        cluster_key: str,
        marker_selection_rows: list[dict[str, str]],
        gene_lookup: dict[str, str],
    ):
        pd = self._pandas()
        source = adata.raw if adata.raw is not None else adata
        score_rows: list[dict[str, Any]] = []
        for cluster in sorted(map(str, adata.obs[cluster_key].drop_duplicates().tolist())):
            cells = adata.obs[cluster_key].astype(str) == cluster
            for row in marker_selection_rows:
                genes = [
                    gene_lookup.get(gene.strip().upper(), gene.strip())
                    for gene in str(row.get('available_markers') or '').split(',')
                    if gene.strip()
                ]
                if not genes:
                    continue
                matrix = source[cells.values, genes].X
                score_rows.append(
                    {
                        'cluster': cluster,
                        'cell_type': row['cell_type'],
                        'marker_count': len(genes),
                        'mean_expression': round(float(matrix.mean()), 6),
                    }
                )
        return pd.DataFrame(score_rows)

    def _annotate_celltypist(self, adata, organism: str, cluster_key: str, model: str | None = None) -> dict[str, str]:
        try:
            import inspect
            import celltypist
            from anndata import AnnData

            selected_model, registered = resolve_celltypist_model(model, organism)
            model_path = Path(celltypist.models.models_path) / registered['filename']
            if not model_path.is_file():
                raise ScPipelineRunnerError(f'服务端尚未安装 CellTypist 模型 {selected_model}')
            if 'counts' not in adata.layers:
                raise ScPipelineRunnerError('CellTypist 缺少原始 counts 层，请重新执行降维聚类')
            classifier_data = AnnData(adata.layers['counts'].copy(), obs=adata.obs.copy(), var=adata.var.copy())
            sc = self._scanpy()
            sc.pp.normalize_total(classifier_data, target_sum=1e4)
            sc.pp.log1p(classifier_data)
            annotate_kwargs: dict[str, Any] = {'model': str(model_path), 'majority_voting': True}
            try:
                sig = inspect.signature(celltypist.annotate)
                if 'over_clustering' in sig.parameters or any(
                    param.kind == inspect.Parameter.VAR_KEYWORD for param in sig.parameters.values()
                ):
                    annotate_kwargs['over_clustering'] = cluster_key
            except (TypeError, ValueError):
                pass
            predictions = celltypist.annotate(classifier_data, **annotate_kwargs)
            pred_adata = predictions.to_adata()
            pred_adata.obs[cluster_key] = adata.obs[cluster_key].values
            pred_adata.obs['cell_type'] = pred_adata.obs['majority_voting']
            annotation_dict: dict[str, str] = {}
            evidence: list[dict[str, Any]] = []
            vote_col = 'predicted_labels' if 'predicted_labels' in pred_adata.obs else 'majority_voting'
            for cluster, group_df in pred_adata.obs.groupby(cluster_key, observed=True):
                cluster_str = str(cluster)
                values = group_df['cell_type'].dropna().astype(str)
                modes = values.mode()
                assigned = str(modes.iloc[0]) if len(modes) == 1 else 'Unknown'
                annotation_dict[cluster_str] = assigned
                vote_counts = group_df[vote_col].dropna().astype(str).value_counts()
                total_cells = int(len(group_df))
                top_label = str(vote_counts.index[0]) if len(vote_counts) else None
                top_fraction = float(vote_counts.iloc[0] / total_cells) if len(vote_counts) and total_cells > 0 else None
                second_fraction = float(vote_counts.iloc[1] / total_cells) if len(vote_counts) > 1 and total_cells > 0 else None
                evidence.append({
                    'cluster': cluster_str,
                    'cell_type': assigned,
                    'candidate': top_label,
                    'score': round(top_fraction, 4) if top_fraction is not None else None,
                    'second_score': round(second_fraction, 4) if second_fraction is not None else None,
                    'score_gap': round(top_fraction - second_fraction, 4) if top_fraction is not None and second_fraction is not None else None,
                    'cell_count': total_cells,
                })
            with model_path.open('rb') as handle:
                model_digest = hashlib.file_digest(handle, 'sha256').hexdigest()
            self._annotation_details = {
                'database': 'CellTypist', 'method': 'celltypist_majority_voting',
                'software_version': celltypist.__version__, 'organism': organism,
                'model_id': selected_model, 'model_version': registered['version'],
                'resource_version': 'sha256:' + model_digest, 'normalization': 'log1p(counts_per_10000)',
                'over_clustering': cluster_key if 'over_clustering' in annotate_kwargs else None,
                'score_metric': 'cluster_voting_purity', 'evidence': evidence,
            }
            return annotation_dict
        except Exception as exc:
            raise ScPipelineRunnerError(f'CellTypist 注释失败: {exc}') from exc

    @staticmethod
    def _normalize_gene_list(value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            raw_values = value.replace('，', ',').replace('\n', ',').split(',')
        elif isinstance(value, list):
            raw_values = value
        else:
            return []
        genes = []
        for item in raw_values:
            gene = str(item).strip()
            if gene and gene not in genes:
                genes.append(gene)
        return genes

    def _write_parameters_snapshot(self, params: dict[str, Any], annotation_dict: dict[str, str]) -> None:
        snapshot = {
            'out_dir': str(self.output_root),
            'pid': (self.pipeline.metadata_json or {}).get('project_id') or self.pipeline.id,
            'organism': params.get('organism') or self.pipeline.species or 'human',
            'database': params.get('database') or 'PanglaoDB',
            'annotation_dict': annotation_dict,
        }
        snapshot.update({k: v for k, v in params.items() if isinstance(v, (str, int, float, bool, list, dict))})
        provenance = getattr(self, '_annotation_details', {})
        if provenance:
            snapshot['annotation_provenance'] = provenance
            snapshot['requested_database'] = params.get('database', 'PanglaoDB')
            snapshot['database'] = provenance['database']
        (self.output_root / 'parameters.json').write_text(
            json.dumps(snapshot, ensure_ascii=False, indent=2),
            encoding='utf-8',
        )
