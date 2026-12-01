"""Run with the spRNA Python for actual AnnData, normalization and decoupler coverage."""

import sys
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest

ad = pytest.importorskip('anndata')
from scipy.sparse import csr_matrix

from backend.app.scPipeline.service.annotation import CellAnnotationMixin
from backend.app.scPipeline.service.common import ScPipelineRunnerError
from backend.app.scPipeline.service.steps.cell_annotation import ScanpyCellAnnotationStepMixin


class AnnotationRunner(CellAnnotationMixin):
    _pandas = staticmethod(lambda: pd)
    _log = staticmethod(lambda _: None)

    @staticmethod
    def _scanpy():
        import scanpy as sc
        return sc


def matrix(values, genes):
    result = ad.AnnData(csr_matrix(np.asarray(values, dtype=float)))
    result.var_names = genes
    result.obs['leiden_0.5'] = pd.Categorical(['0'] * len(values))
    return result


def test_local_markers_without_expression_are_unknown():
    runner = AnnotationRunner()
    data = matrix([[0, 0], [0, 0]], ['CD3D', 'CD3E'])
    assert runner._annotate_by_marker_dict(data, 'human', 'leiden_0.5') == {'0': 'Unknown'}
    details = runner._annotation_details
    assert details['database'] == 'marker_dict'
    assert details['resource_version'].startswith('sha256:')
    assert details['evidence'][0]['expressed_marker_count'] == 0
    assert details['evidence'][0]['score'] == 0


def test_tied_marker_candidates_remain_unknown():
    data = matrix([[2, 2]], ['CD3D', 'MS4A1'])
    scores = pd.DataFrame({'T Cell': [2], 'B Cell': [2]}, index=['0'])
    labels, evidence = AnnotationRunner._assign_annotation_scores(
        data, 'leiden_0.5', scores, {'T Cell': ['CD3D'], 'B Cell': ['MS4A1']},
    )
    assert labels == {'0': 'Unknown'}
    assert evidence[0]['score_gap'] == 0


def test_panglaodb_uses_installed_decoupler_v2_api(monkeypatch):
    dc = pytest.importorskip('decoupler')
    rng = np.random.default_rng(42)
    values = rng.poisson(3, (12, 40)).astype(float)
    values[:6, :3] += 15
    values[6:, 3:6] += 15
    data = matrix(values, [f'Gene{i}' for i in range(40)])
    data.obs['leiden_0.5'] = pd.Categorical(['0'] * 6 + ['1'] * 6)
    markers = pd.DataFrame({
        'cell_type': ['Type A'] * 3 + ['Type B'] * 3,
        'genesymbol': list(data.var_names[:6]),
        'canonical_marker': [True] * 6, 'human': [True] * 6,
    })
    resource = Mock(return_value=markers)
    monkeypatch.setattr(dc.op, 'resource', resource)
    runner = AnnotationRunner()
    labels = runner._annotate_panglaodb(data, 'human', 'leiden_0.5')
    assert labels == {'0': 'Type A', '1': 'Type B'}
    assert runner._annotation_details['method'] == 'decoupler.mt.ulm'
    assert runner._annotation_details['software_version'] == dc.__version__
    assert 'fallback_reason' not in runner._annotation_details
    assert all('padj' in item and item['padj'] < 0.05 for item in runner._annotation_details['evidence'])
    resource.assert_called_once_with(name='PanglaoDB', organism='human')
    assert list(data.var_names) == [f'Gene{i}' for i in range(40)]


def test_panglaodb_handles_over_22000_genes_and_rejects_zero_and_ubiquitous_sets(monkeypatch):
    dc = pytest.importorskip('decoupler')
    rng = np.random.default_rng(7)
    n_genes = 22500
    genes = [f'G{i}' for i in range(n_genes)]
    # 4 clusters x 4 cells = 16 cells, sparse matrix with realistic >21,053 gene space
    values = rng.uniform(0.0, 0.4, size=(16, n_genes))
    values[0:4, 0:5] += 5.0    # Cluster 0: TypeA
    values[4:8, 5:10] += 5.0   # Cluster 1: TypeB
    values[:, 10:15] = 8.0     # Ubiquitous housekeeping genes across all clusters
    values[:, 15:20] = 0.0     # Zero-expression gene set everywhere
    data = matrix(values, genes)
    data.obs['leiden_0.5'] = pd.Categorical(['0'] * 4 + ['1'] * 4 + ['2'] * 4 + ['3'] * 4)
    markers = pd.DataFrame({
        'cell_type': ['TypeA'] * 5 + ['TypeB'] * 5 + ['Ubiquitous'] * 5 + ['TypeZero'] * 5,
        'genesymbol': genes[:20],
        'canonical_marker': [True] * 20,
        'human': [True] * 20,
    })
    monkeypatch.setattr(dc.op, 'resource', Mock(return_value=markers))
    runner = AnnotationRunner()
    labels = runner._annotate_panglaodb(data, 'human', 'leiden_0.5')
    assert 'fallback_reason' not in runner._annotation_details
    assert runner._annotation_details['method'] == 'decoupler.mt.ulm'
    assert labels['0'] == 'TypeA'
    assert labels['1'] == 'TypeB'
    assert labels['2'] == 'Unknown'
    assert labels['3'] == 'Unknown'


def test_marker_dict_cluster_specificity_prevents_macrophage_to_neutrophil_misassignment():
    # Cluster 0: Macrophage expressing canonical C1QA/C1QB/CD68/CD163 + high HLA-DRA (MHC-II)
    # Cluster 1: T Cell expressing CD3D/CD3E/CD3G
    # Cluster 2: Neutrophil expressing S100A8/S100A9/CSF3R/FCGR3B/CXCR2
    genes = [
        'C1QA', 'C1QB', 'CD68', 'CD163', 'ITGAM', 'HLA-DRA',
        'CD3D', 'CD3E', 'CD3G',
        'S100A8', 'S100A9', 'CSF3R', 'FCGR3B', 'CXCR2',
    ]
    rows = [
        [5, 5, 4, 4, 3, 9, 0, 0, 0, 0, 0, 0, 0, 0],  # Macrophage
        [5, 5, 4, 4, 3, 9, 0, 0, 0, 0, 0, 0, 0, 0],  # Macrophage
        [0, 0, 0, 0, 0, 0, 4, 4, 3, 0, 0, 0, 0, 0],  # T Cell
        [0, 0, 0, 0, 0, 0, 4, 4, 3, 0, 0, 0, 0, 0],  # T Cell
        [0, 0, 0, 0, 1, 0, 0, 0, 0, 5, 5, 4, 4, 4],  # Neutrophil
        [0, 0, 0, 0, 1, 0, 0, 0, 0, 5, 5, 4, 4, 4],  # Neutrophil
    ]
    data = matrix(rows, genes)
    data.obs['leiden_0.5'] = pd.Categorical(['0', '0', '1', '1', '2', '2'])
    runner = AnnotationRunner()
    labels = runner._annotate_by_marker_dict(data, 'human', 'leiden_0.5')
    assert labels == {'0': 'Macrophage', '1': 'T Cell', '2': 'Neutrophil'}


def test_fallback_records_actual_resource_and_failure(monkeypatch):
    fake = SimpleNamespace(op=SimpleNamespace(resource=Mock(side_effect=OSError('resource unavailable'))))
    monkeypatch.setitem(sys.modules, 'decoupler', fake)
    runner = AnnotationRunner()
    labels = runner._annotate_panglaodb(matrix([[4, 2]], ['CD3D', 'CD3E']), 'human', 'leiden_0.5')
    assert labels == {'0': 'T Cell'}
    assert runner._annotation_details['database'] == 'marker_dict'
    assert runner._annotation_details['requested_database'] == 'PanglaoDB'
    assert runner._annotation_details['fallback_reason'] == 'resource unavailable'


def test_celltypist_normalizes_count_copy_and_uses_registered_path(tmp_path, monkeypatch):
    data = matrix([[0.2, 0.4], [0.7, 0.1]], ['CD3D', 'CD3E'])
    counts = csr_matrix([[3, 1], [2, 6]])
    data.layers['counts'] = counts.copy()
    model_path = tmp_path / 'Immune_All_High.pkl'
    model_path.write_bytes(b'registered fixture, not deserialized')
    captured = {}

    def annotate(input_data, *, model, majority_voting, over_clustering=None):
        captured.update(data=input_data, model=model, over_clustering=over_clustering)
        classified = input_data.copy()
        classified.obs['majority_voting'] = 'T Cell'
        classified.obs['predicted_labels'] = ['T Cell', 'T Cell']
        return SimpleNamespace(to_adata=lambda: classified)

    monkeypatch.setitem(sys.modules, 'celltypist', SimpleNamespace(
        annotate=annotate, models=SimpleNamespace(models_path=str(tmp_path)), __version__='test',
    ))
    runner = AnnotationRunner()
    assert runner._annotate_celltypist(data, 'human', 'leiden_0.5') == {'0': 'T Cell'}
    normalized = np.expm1(captured['data'].X.toarray())
    np.testing.assert_allclose(normalized.sum(axis=1), 10000, rtol=1e-5)
    np.testing.assert_array_equal(data.layers['counts'].toarray(), counts.toarray())
    np.testing.assert_allclose(data.X.toarray(), [[0.2, 0.4], [0.7, 0.1]])
    assert captured['model'] == str(model_path)
    assert captured['over_clustering'] == 'leiden_0.5'
    assert runner._annotation_details['model_id'] == 'Immune_All_High.pkl'
    assert runner._annotation_details['over_clustering'] == 'leiden_0.5'
    assert runner._annotation_details['evidence'] == [{
        'cluster': '0',
        'cell_type': 'T Cell',
        'candidate': 'T Cell',
        'score': 1.0,
        'second_score': None,
        'score_gap': None,
        'cell_count': 2,
    }]


def test_celltypist_rejects_arbitrary_path_before_model_loading(monkeypatch):
    annotate = Mock()
    monkeypatch.setitem(sys.modules, 'celltypist', SimpleNamespace(annotate=annotate))
    with pytest.raises(ScPipelineRunnerError, match='登记的模型 ID'):
        AnnotationRunner()._annotate_celltypist(matrix([[1]], ['CD3D']), 'human', 'leiden_0.5', '/tmp/user.pkl')
    annotate.assert_not_called()


def step_runner(tmp_path):
    class Runner(AnnotationRunner, ScanpyCellAnnotationStepMixin):
        pass

    runner = Runner()
    data = matrix([[1, 2]], ['CD3D', 'CD3E'])
    data.obs['Sample'], data.obs['Group'] = 'S1', 'G1'
    data.obsm['X_umap'] = np.zeros((1, 2))
    annotation_dir = tmp_path / '06-Cell_type_annotation'
    annotation_dir.mkdir()
    runner.pipeline = SimpleNamespace(species='human')
    runner._annotation_result_h5ad_path = lambda: annotation_dir / 'result.h5ad'
    runner._read_h5ad = lambda _: data.copy()
    runner._standardize_sample_group_obs = lambda _: None
    runner._sample_col = lambda _: 'Sample'
    runner._group_col = lambda _: 'Group'
    runner._step_dir = lambda _: annotation_dir
    runner._cluster_key = lambda *_: 'leiden_0.5'
    runner._pyplot = lambda: SimpleNamespace(close=lambda _: None)
    runner._logs = lambda _: []
    runner._file_url = lambda path: path
    runner._write_h5ad = Mock()
    runner._write_parameters_snapshot = Mock()
    runner._plot_embedding = Mock()
    runner._plot_split_embedding = Mock()
    runner._plot_embedding_grid = Mock()
    runner._plot_celltype_proportion = Mock()
    runner._table = lambda frame: {'columns': list(frame.columns), 'data': frame.to_dict('records')}
    runner._file_item = lambda name, path: {'name': name, 'path': path}
    return runner, annotation_dir


def test_plot_only_never_writes_main_annotation_or_reuses_missing_gene_plot(tmp_path):
    runner, annotation_dir = step_runner(tmp_path)
    (annotation_dir / 'marker_expression_dotplot.png').write_bytes(b'old')
    result = runner.run_cell_annotation({
        'annotation_action': 'plot_marker_expression', 'gene_expression_genes': ['MISSING'],
    })
    assert result.result_data['annotation_completed'] is False
    assert result.result_path is None
    assert 'Gene expression Dotplot' not in result.result_data['images']
    assert not (annotation_dir / 'marker_expression_dotplot.png').exists()
    runner._write_h5ad.assert_not_called()
    runner._write_parameters_snapshot.assert_not_called()


def test_manual_revision_removes_previous_automatic_evidence(tmp_path):
    runner, annotation_dir = step_runner(tmp_path)
    evidence_path = annotation_dir / 'annotation_evidence.xls'
    evidence_path.write_text('old automatic evidence')
    result = runner.run_cell_annotation({'annotation_action': 'manual_revision', 'annotations': {'0': 'T Cell'}})
    assert result.result_data['annotation_completed'] is True
    assert result.result_data['annotation_provenance']['method'] == 'manual_revision'
    assert 'annotation_evidence' not in result.result_data['tables']
    assert not evidence_path.exists()
    assert all(item['name'] != 'annotation_evidence.xls' for item in result.result_data['files'])
