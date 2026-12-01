from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest

from backend.app.scPipeline.service.common import ScPipelineRunnerError
from backend.app.scPipeline.service.report import ReportMixin
from backend.app.scPipeline.service.io import PipelineIOMixin
from backend.app.scPipeline.service.steps.cluster import ScanpyClusterStepMixin
from backend.app.scPipeline.service.steps.qc import ScanpyQCStepMixin


class Matrix:
    def __init__(self, cells=24, genes=64):
        self.X = np.ones((cells, genes))
        self.obs = pd.DataFrame({
            'Sample': ['fixture'] * cells, 'Group': ['test'] * cells,
            'n_genes_by_counts': [genes] * cells, 'total_counts': [genes] * cells,
            'pct_counts_mt': [0.0] * cells, 'pct_counts_ribo': [0.0] * cells,
            'total_counts_mt': [0.0] * cells,
        }, index=[f'cell{i}' for i in range(cells)])
        self.var = pd.DataFrame(index=[f'gene{i}' for i in range(genes)])
        self.layers, self.obsm, self.uns = {}, {}, {}
        self.raw = None

    @property
    def n_obs(self):
        return self.X.shape[0]

    @property
    def n_vars(self):
        return self.X.shape[1]

    @property
    def obs_names(self):
        return self.obs.index

    @property
    def var_names(self):
        return self.var.index

    def copy(self):
        return deepcopy(self)

    def __getitem__(self, keys):
        rows, columns = keys if isinstance(keys, tuple) else (keys, slice(None))
        rows = np.asarray(rows) if isinstance(rows, pd.Series) else rows
        columns = np.asarray(columns) if isinstance(columns, pd.Series) else columns
        result = self.copy()
        result.X = self.X[rows, :][:, columns].copy()
        result.obs = self.obs.iloc[rows].copy()
        result.var = self.var.iloc[columns].copy()
        return result


class Runner(ScanpyQCStepMixin, ScanpyClusterStepMixin):
    def __init__(self, root, matrix=None):
        self.output_root = root
        filtered = root / '03-Cell_filter/filtered.h5ad'
        filtered.parent.mkdir(parents=True, exist_ok=True)
        filtered.write_bytes(b'fixture input')
        self.matrix = matrix or Matrix()
        self.messages, self.manifest = [], []
        self.sc = SimpleNamespace(pp=SimpleNamespace(), tl=SimpleNamespace(), pl=SimpleNamespace())
        self.sc.pp.filter_cells = Mock()
        self.sc.pp.filter_genes = Mock()
        self.scrub = SimpleNamespace(Scrublet=Mock())
        self._pyplot = lambda: SimpleNamespace(close=Mock())
        self._standardize_sample_group_obs = lambda _: None
        self._ensure_qc_h5ad = lambda _: None
        self._ensure_filtered_h5ad = lambda: None
        self._normalize_gene_set_filters = lambda _: []
        self._read_uns_json_list = lambda *args, **kwargs: []
        self._plot_scrublet_scores = lambda *args: None
        self._read_h5ad = lambda _: self.matrix
        self._scanpy = lambda: self.sc
        self._scrublet = lambda: self.scrub
        self._sample_col = lambda _: 'Sample'
        self._group_col = lambda _: 'Group'
        self._log = self.messages.append
        self._logs = lambda _: self.messages
        self._normalize_batch_effect = lambda value: str(value)
        self._resolution_label = lambda value: str(value)
        self._pandas = lambda: pd
        self._table = lambda value: value.to_dict('records')
        self._file_url = lambda path: path
        self._file_item = lambda name, path, *args: {'name': name, 'path': path}
        self._write_h5ad = lambda adata, path: path.write_bytes(b'fixture')
        self._available_memory_bytes = lambda: 10**12

    def _step_dir(self, step):
        path = self.output_root / ('04-Dimension_reduction_cluster' if step == 'cluster' else '03-Cell_filter')
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _plot_embedding(self, adata, basis, color, path, **kwargs):
        assert 'X_' + basis in adata.obsm
        self._save_fig(None, path)

    def _save_fig(self, plt, path, **kwargs):
        path.with_suffix('.png').write_bytes(b'fixture')

    def _plot_split_embedding(self, *args, **kwargs):
        pass

    def _plot_embedding_grid(self, adata, basis, colors, path, **kwargs):
        self._save_fig(None, path)


def prepare_cluster(runner):
    for name in ('normalize_total', 'log1p', 'regress_out', 'scale', 'neighbors'):
        setattr(runner.sc.pp, name, Mock())
    def hvg(adata, **kwargs):
        adata.var['highly_variable'] = True
    def pca(adata, n_comps, **kwargs):
        adata.obsm['X_pca'] = np.zeros((adata.n_obs, n_comps))
        adata.uns['pca'] = {}
    def embedding(adata, basis):
        adata.obsm['X_' + basis] = np.zeros((adata.n_obs, 2))
    def cluster(adata, key_added, **kwargs):
        adata.obs[key_added] = pd.Categorical([str(i % 2) for i in range(adata.n_obs)])
    runner.sc.pp.highly_variable_genes = Mock(side_effect=hvg)
    runner.sc.tl.pca = Mock(side_effect=pca)
    runner.sc.tl.umap = Mock(side_effect=lambda adata: embedding(adata, 'umap'))
    runner.sc.tl.tsne = Mock(side_effect=lambda adata, **kw: embedding(adata, 'tsne'))
    runner.sc.tl.leiden = Mock(side_effect=cluster)
    runner.sc.tl.louvain = Mock(side_effect=cluster)
    for name in ('highly_variable_genes', 'pca_variance_ratio', 'correlation_matrix'):
        setattr(runner.sc.pl, name, Mock())


@pytest.mark.parametrize('cells,genes', [(0, 20), (10, 0), (0, 0)])
def test_empty_qc_input_fails_before_metrics(cells, genes):
    with pytest.raises(ScPipelineRunnerError, match='无可用数据'):
        ScanpyQCStepMixin._require_nonempty_data(SimpleNamespace(n_obs=cells, n_vars=genes), '过滤后')


@pytest.mark.parametrize('stage', ['cells', 'genes'])
def test_filter_stops_when_thresholds_remove_all_data(tmp_path, stage):
    runner = Runner(tmp_path)
    def remove(adata, **kwargs):
        if stage == 'cells':
            adata.X = adata.X[:0, :]
            adata.obs = adata.obs.iloc[:0]
        else:
            adata.X = adata.X[:, :0]
            adata.var = adata.var.iloc[:0]
    operation = runner.sc.pp.filter_cells if stage == 'cells' else runner.sc.pp.filter_genes
    operation.side_effect = remove
    with pytest.raises(ScPipelineRunnerError, match='无可用数据'):
        runner.run_cell_filter({})
    runner.scrub.Scrublet.assert_not_called()


def test_scrublet_small_sample_is_an_error_not_zero_scores(tmp_path):
    runner = Runner(tmp_path, Matrix(cells=9))
    with pytest.raises(ScPipelineRunnerError, match='fixture.*9 个细胞'):
        runner.run_cell_filter({})
    runner.scrub.Scrublet.assert_not_called()


@pytest.mark.parametrize('errors', [
    [ValueError('no genes remaining')],
    [ValueError('n_components=20 must be between 1 and min(n_samples, n_features)=2 with svd_solver=arpack'),
     ValueError('still too few genes')],
])
def test_scrublet_failures_keep_sample_context(tmp_path, errors):
    runner = Runner(tmp_path)
    operation = Mock(side_effect=errors)
    runner.scrub.Scrublet.return_value.scrub_doublets = operation
    with pytest.raises(ScPipelineRunnerError, match='样本 fixture.*Scrublet.*24 cells'):
        runner.run_cell_filter({})
    assert operation.call_count == len(errors)


def test_filter_rejects_all_predicted_doublets(tmp_path):
    runner = Runner(tmp_path)
    runner.scrub.Scrublet.return_value.scrub_doublets.return_value = (np.ones(24), np.ones(24, dtype=bool))
    with pytest.raises(ScPipelineRunnerError, match='去除双细胞后无可用数据'):
        runner.run_cell_filter({})


@pytest.mark.parametrize('cells,hvg,pcs,neighbors', [(0, 10, 20, 20), (3, 10, 20, 20), (20, 2, 20, 20), (20, 10, 0, 20), (20, 10, 20, 1)])
def test_invalid_cluster_dimensions_fail(cells, hvg, pcs, neighbors):
    with pytest.raises(ScPipelineRunnerError):
        ScanpyClusterStepMixin._cluster_dimensions(cells, hvg, pcs, neighbors)


def test_small_cluster_uses_available_dimensions_and_valid_tsne(tmp_path):
    runner = Runner(tmp_path)
    prepare_cluster(runner)
    result = runner.run_cluster({'n_pcs': 50, 'n_neighbors': 100})
    assert runner.sc.tl.pca.call_args.kwargs['n_comps'] == 23
    assert runner.sc.pp.neighbors.call_args.kwargs == {'n_neighbors': 23, 'n_pcs': 23, 'use_rep': 'X_pca'}
    assert runner.sc.tl.tsne.call_args.kwargs['perplexity'] == pytest.approx(23 / 3)
    assert result.result_data['stats']['requested_n_pcs'] == 50
    assert result.result_data['stats']['n_pcs'] == 23
    assert 'TSNE' in result.result_data['images']


def test_normal_cluster_keeps_default_pca_neighbors_and_tsne(tmp_path):
    runner = Runner(tmp_path, Matrix(200, 100))
    prepare_cluster(runner)
    runner.run_cluster({})
    assert runner.sc.tl.pca.call_args.kwargs['n_comps'] == 50
    assert runner.sc.pp.neighbors.call_args.kwargs['n_pcs'] == 20
    assert runner.sc.pp.neighbors.call_args.kwargs['n_neighbors'] == 20
    assert runner.sc.tl.tsne.call_args.kwargs['perplexity'] == 30


def test_skipping_tsne_removes_old_outputs_and_phantom_artifacts(tmp_path):
    runner = Runner(tmp_path)
    prepare_cluster(runner)
    out = runner._step_dir('cluster')
    for base in ('tsne_dimplot', 'tsne_sample_dimplot', 'tsne_group_dimplot'):
        for suffix in ('.png', '.pdf'):
            (out / (base + suffix)).write_bytes(b'old')
    runner.matrix.obsm['X_tsne'] = np.zeros((24, 2))
    result = runner.run_cluster({'compute_tsne': False})
    runner.sc.tl.tsne.assert_not_called()
    assert not list(out.glob('tsne_*'))
    assert 'X_tsne' not in runner.matrix.obsm
    assert 'TSNE' not in result.result_data['images']
    assert result.result_data['stats']['compute_tsne'] is False
    assert '跳过 t-SNE' in result.result_data['message']


@pytest.mark.parametrize('value', ['false', 0, None])
def test_compute_tsne_requires_boolean(tmp_path, value):
    runner = Runner(tmp_path)
    with pytest.raises(ScPipelineRunnerError, match='布尔值'):
        runner.run_cluster({'compute_tsne': value})


def test_regression_memory_shortage_stops_before_dense_conversion(tmp_path):
    runner = Runner(tmp_path)
    prepare_cluster(runner)
    runner._available_memory_bytes = lambda: 1024
    with pytest.raises(ScPipelineRunnerError, match='当前可用内存'):
        runner.run_cluster({'regress_out': True})
    runner.sc.pp.regress_out.assert_not_called()


def test_cluster_defaults_regress_out_to_false_and_computes_single_resolution(tmp_path):
    runner = Runner(tmp_path)
    prepare_cluster(runner)
    result = runner.run_cluster({'resolution': 0.6})
    runner.sc.pp.regress_out.assert_not_called()
    assert runner.sc.tl.leiden.call_count == 1
    assert runner.sc.tl.leiden.call_args.kwargs['resolution'] == 0.6
    assert result.result_data['stats']['regress_out'] is False


def test_cluster_fast_path_reuses_existing_embedding_when_only_resolution_changes(tmp_path):
    runner = Runner(tmp_path)
    prepare_cluster(runner)
    runner.run_cluster({'resolution': 0.5, 'n_pcs': 10, 'n_neighbors': 10})
    assert runner.sc.tl.pca.call_count == 1
    assert runner.sc.pp.neighbors.call_count == 1
    assert runner.sc.tl.umap.call_count == 1
    assert runner.sc.tl.leiden.call_count == 1

    result = runner.run_cluster({'resolution': 0.8, 'n_pcs': 10, 'n_neighbors': 10})
    assert runner.sc.tl.pca.call_count == 1
    assert runner.sc.pp.neighbors.call_count == 1
    assert runner.sc.tl.umap.call_count == 1
    assert runner.sc.tl.leiden.call_count == 2
    assert runner.sc.tl.leiden.call_args.kwargs['resolution'] == 0.8
    assert 'leiden_0.8' in runner.matrix.obs.columns
    assert result.result_data['stats']['resolution'] == 0.8



def test_changed_filtered_input_invalidates_cached_embedding(tmp_path):
    runner = Runner(tmp_path)
    prepare_cluster(runner)
    params = {'resolution': 0.5, 'n_pcs': 10, 'n_neighbors': 10}
    runner.run_cluster(params)
    (tmp_path / '03-Cell_filter/filtered.h5ad').write_bytes(b'different input generation')

    runner.run_cluster({**params, 'resolution': 0.8})
    assert runner.sc.tl.pca.call_count == 2
    assert runner.sc.pp.neighbors.call_count == 2
    assert runner.sc.tl.umap.call_count == 2
    assert runner.matrix.uns['active_cluster_key'] == 'leiden_0.8'


def test_parameters_snapshot_is_valid_json_and_platform_texts_load(tmp_path):
    import json
    from backend.app.scPipeline.service.annotation import CellAnnotationMixin

    dummy = SimpleNamespace(
        output_root=tmp_path,
        pipeline=SimpleNamespace(id=9, species='human', metadata_json={'project_id': 'P001', 'tissue': 'c4'}),
    )
    CellAnnotationMixin._write_parameters_snapshot(dummy, {'database': 'PanglaoDB', 'tissue': 'lung'}, {'0': 'T cell'})
    loaded = json.loads((tmp_path / 'parameters.json').read_text(encoding='utf-8'))
    assert loaded['pid'] == 'P001'
    assert loaded['annotation_dict'] == {'0': 'T cell'}
    assert loaded['tissue'] == 'lung'

    ctx = ReportMixin._platform_report_context(dummy)
    assert 'DNBelab C4' in ctx['platform_name']
    assert ctx['platform_tech_route_image'].endswith('C4_tech_router.png')


def test_scanpy_runner_cli_imports_without_sqlalchemy():
    import subprocess
    import sys
    from backend.app.scPipeline.service import scanpy_runner

    code = (
        "import builtins, runpy, sys; "
        "real_import = builtins.__import__; "
        "builtins.__import__ = lambda name, *a, **kw: (_ for _ in ()).throw(ModuleNotFoundError(name)) if name == 'sqlalchemy' else real_import(name, *a, **kw); "
        f"sys.argv = [{str(Path(scanpy_runner.__file__).resolve())!r}, '--help']; "
        f"runpy.run_path({str(Path(scanpy_runner.__file__).resolve())!r}, run_name='__main__')"
    )
    completed = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True)
    assert completed.returncode == 0
    assert '--context' in completed.stdout


def test_memavailable_is_read_in_bytes(monkeypatch):
    monkeypatch.setattr(Path, 'read_text', lambda *args, **kwargs: 'MemTotal: 8192 kB\nMemAvailable:   1234 kB\n')
    assert ScanpyClusterStepMixin._available_memory_bytes() == 1234 * 1024


def test_report_export_stamp_skips_conversion_and_closes_backed_h5ad(tmp_path, monkeypatch):
    h5ad_dir = tmp_path / '06-Cell_type_annotation'
    h5ad_dir.mkdir(parents=True)
    h5ad_path = h5ad_dir / 'result.h5ad'
    h5ad_path.write_bytes(b'h5ad')
    rds_path = tmp_path / 'result.rds'
    rds_path.write_bytes(b'rds')

    import backend.app.scPipeline.service.report as report_module
    conversion = Mock(side_effect=AssertionError('valid export stamp should skip conversion'))
    monkeypatch.setattr(report_module.subprocess, 'run', conversion)

    class DummyReportRunner(ReportMixin, PipelineIOMixin):
        def __init__(self):
            self.output_root = tmp_path
            self.pipeline = SimpleNamespace(id=1, species='human', metadata_json={'project_id': 'P1', 'tissue': '10x'})
            self.logs = []
            self.closed = False
            self.backed_arg = None

        def _log(self, msg):
            self.logs.append(msg)

        def _logs(self, _step):
            return self.logs

        def _saved_cluster_params(self, _default):
            return {'compute_tsne': True}

        def _read_h5ad(self, _rel, *, backed=None):
            self.backed_arg = backed
            matrix = Matrix(cells=4, genes=5)
            matrix.obs['cell_type'] = ['T cell'] * 4
            matrix.obs['leiden_0.5'] = ['0'] * 4
            matrix.file = SimpleNamespace(close=lambda: setattr(self, 'closed', True))
            return matrix

        def _standardize_sample_group_obs(self, _adata):
            pass

        def _sample_col(self, _adata):
            return 'Sample'

        def _render_report_html(self, report_path):
            report_path.write_text('<html></html>', encoding='utf-8')

        def _file_item(self, name, path, kind=None):
            return {'name': name, 'path': path, 'type': kind}

    runner = DummyReportRunner()
    runner._write_rds_stamp(h5ad_path, rds_path)
    with pytest.raises(ScPipelineRunnerError, match='客户姓名'):
        runner.run_report({'project_id': 'P1', 'project_title': 'T', 'customer_unit': 'U'})
    assert runner.backed_arg is None

    runner.run_report({'project_id': 'P1', 'project_title': 'T', 'customer_unit': 'U', 'customer_name': 'C'})
    assert runner.backed_arg == 'r'
    assert runner.closed is True
    conversion.assert_not_called()

    runner.run_report({'project_id': 'P1', 'project_title': 'T2', 'customer_unit': 'U', 'customer_name': 'C'})
    conversion.assert_not_called()


def test_cluster_key_uses_saved_cluster_params_and_removes_stale_resolution_columns(tmp_path):
    from backend.app.scPipeline.service.io import PipelineIOMixin

    class CombinedRunner(Runner, PipelineIOMixin):
        pass

    runner = CombinedRunner(tmp_path)
    prepare_cluster(runner)
    runner.run_cluster({'resolution': 0.5, 'n_pcs': 10, 'n_neighbors': 10})
    assert 'leiden_0.5' in runner.matrix.obs.columns
    assert 'resolution.0.5' in runner.matrix.obs.columns

    runner.run_cluster({'resolution': 0.8, 'n_pcs': 10, 'n_neighbors': 10})
    assert 'leiden_0.5' not in runner.matrix.obs.columns
    assert 'resolution.0.5' not in runner.matrix.obs.columns
    assert 'leiden_0.8' in runner.matrix.obs.columns
    assert 'resolution.0.8' in runner.matrix.obs.columns
    assert runner._cluster_key({}, runner.matrix) == 'leiden_0.8'
    assert runner.sc.pp.normalize_total.call_args.kwargs == {'target_sum': 10000.0}
