"""Regression tests for Phase 2 bioinformatics correctness and memory optimizations."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest

from backend.app.scPipeline.service.annotation import CellAnnotationMixin
from backend.app.scPipeline.service.common import ScPipelineRunnerError
from backend.app.scPipeline.service.steps.artifact import ScanpyArtifactMixin
from backend.app.scPipeline.service.steps.cell_annotation import ScanpyCellAnnotationStepMixin
from backend.app.scPipeline.service.steps.marker import ScanpyMarkerStepMixin
from backend.tests.scPipeline.test_data_boundaries import Matrix, Runner, prepare_cluster


# ---------------------------------------------------------------------------
# P1 #4 & #5: qc.py Scrublet parameters, inclusive bounds, default ribo=100, single-mask filter
# ---------------------------------------------------------------------------


def test_qc_filter_preserves_high_ribo_lymphocytes_uses_inclusive_bounds_and_single_mask(tmp_path):
    # Track how many base-filter slices happen before Scrublet runs (1 combined mask vs 4 separate copies)
    slice_calls = {'before_scrublet': 0, 'scrublet_started': False}

    class _TrackedMatrix(Matrix):
        def __getitem__(self, keys):
            if not slice_calls['scrublet_started']:
                slice_calls['before_scrublet'] += 1
            return super().__getitem__(keys)

    matrix = _TrackedMatrix(cells=20, genes=30)
    # Healthy lymphocytes with 45% ribo and 0% mt
    matrix.obs['pct_counts_ribo'] = 45.0
    matrix.obs['pct_counts_mt'] = 0.0

    runner = Runner(tmp_path, matrix)
    runner._plot_qc = lambda *_, **__: None
    runner._plot_custom_qc_gene_sets = lambda *_, **__: {}
    runner._export_per_sample_qc = lambda *_, **__: None
    scrub_instance = Mock(threshold_=0.3)

    def fake_scrub_doublets(**kwargs):
        slice_calls['scrublet_started'] = True
        return np.full(20, 0.05), np.zeros(20, dtype=bool)

    scrub_instance.scrub_doublets = Mock(side_effect=fake_scrub_doublets)
    runner.scrub.Scrublet.return_value = scrub_instance

    result = runner.run_cell_filter({'pct_counts_mt': 0, 'expected_doublet_rate': 0.06})
    assert result.result_data['stats']['cells_after'] == 20
    assert result.result_data['stats']['pct_counts_ribo'] == 100.0
    # Verify Scrublet received deterministic random_state=0, fraction rate 0.06 (not 0.0006!), and min_counts=2/min_cells=3
    scrub_init_kwargs = runner.scrub.Scrublet.call_args.kwargs
    assert scrub_init_kwargs['expected_doublet_rate'] == pytest.approx(0.06)
    assert scrub_init_kwargs['random_state'] == 0
    scrub_run_kwargs = scrub_instance.scrub_doublets.call_args.kwargs
    assert scrub_run_kwargs['min_counts'] == 2
    assert scrub_run_kwargs['min_cells'] == 3
    assert scrub_run_kwargs['min_gene_variability_pctl'] == 85
    # 1 combined base-filter slice + 1 per-sample Scrublet slice (was 4 base-filter slices + 1 = 5)
    assert slice_calls['before_scrublet'] == 2


def test_qc_filter_supports_auto_doublet_threshold(tmp_path):
    matrix = Matrix(cells=20, genes=30)
    runner = Runner(tmp_path, matrix)
    runner._plot_qc = lambda *_, **__: None
    runner._plot_custom_qc_gene_sets = lambda *_, **__: {}
    runner._export_per_sample_qc = lambda *_, **__: None

    scores = np.array([0.1] * 18 + [0.4, 0.45])
    auto_preds = np.array([False] * 18 + [True, True])
    scrub_instance = Mock(threshold_=0.35)
    scrub_instance.scrub_doublets.return_value = (scores, auto_preds)
    runner.scrub.Scrublet.return_value = scrub_instance

    # Explicit doublet_score=0.9 would keep all 20, but auto_doublet_threshold=True uses Scrublet's 0.35 bimodal cutoff
    result = runner.run_cell_filter({'doublet_score': 0.9, 'auto_doublet_threshold': True})
    assert result.result_data['stats']['cells_after'] == 18


# ---------------------------------------------------------------------------
# P1 #6 & #7: cluster.py removes redundant normalized/raw matrices, batch-aware HVG, random_state=0
# ---------------------------------------------------------------------------


def test_cluster_eliminates_redundant_matrices_and_uses_batch_hvg_and_seed(tmp_path, monkeypatch):
    matrix = Matrix(cells=24, genes=40)
    matrix.obs['Sample'] = ['S1'] * 12 + ['S2'] * 12
    runner = Runner(tmp_path, matrix)
    prepare_cluster(runner)

    captured_harmony = {}

    def fake_run_harmony(data, obs, sample_col, **kwargs):
        captured_harmony.update(shape=data.shape, sample_col=sample_col, kwargs=kwargs)
        return SimpleNamespace(Z_corr=data)

    monkeypatch.setitem(__import__('sys').modules, 'harmonypy', SimpleNamespace(run_harmony=fake_run_harmony))

    runner.run_cluster({'batch_effect': 'harmony', 'n_pcs': 8, 'n_neighbors': 10, 'resolution': 0.5})

    # No redundant normalized layer or full adata.raw duplicate
    assert 'counts' in runner.matrix.layers
    assert 'normalized' not in runner.matrix.layers
    assert runner.matrix.raw is None
    # Batch-aware HVG was invoked with batch_key='Sample'
    assert runner.sc.pp.highly_variable_genes.call_args.kwargs['batch_key'] == 'Sample'
    # Deterministic seeds passed to PCA, Harmony, and Leiden
    assert runner.sc.tl.pca.call_args.kwargs['random_state'] == 0
    assert runner.sc.tl.leiden.call_args.kwargs['random_state'] == 0
    # Harmony received only n_pcs=8 (not all 23 PCs!)
    assert captured_harmony['shape'] == (24, 8)
    assert captured_harmony['kwargs'] == {'random_state': 0}


# ---------------------------------------------------------------------------
# P1 #8 & #13: artifact.py StringDtype/bool classification + split UMAP global palette & legend
# ---------------------------------------------------------------------------


class _ArtifactRunner(ScanpyArtifactMixin):
    def __init__(self, plt_mod):
        self._plt = plt_mod
        self.saved_figures = []

    _numpy = staticmethod(lambda: np)

    def _pyplot(self):
        return self._plt

    def _save_fig(self, plt_mod, path_without_suffix: Path, width: float = 5, height: float = 5) -> None:
        self.saved_figures.append(plt_mod.gcf())


def test_artifact_treats_string_dtype_and_bool_as_categorical():
    assert ScanpyArtifactMixin._is_categorical_series(pd.Series(['a', 'b'], dtype='string')) is True
    assert ScanpyArtifactMixin._is_categorical_series(pd.Series([True, False], dtype=bool)) is True
    assert ScanpyArtifactMixin._is_categorical_series(pd.Series(pd.Categorical(['0', '1']))) is True
    assert ScanpyArtifactMixin._is_categorical_series(pd.Series([1.0, 2.5], dtype='float64')) is False
    assert ScanpyArtifactMixin._is_categorical_series(pd.Series([1, 2], dtype='int64')) is False


def test_split_embedding_keeps_identical_colors_bounds_and_full_legend_across_groups(tmp_path):
    ad = pytest.importorskip('anndata')
    matplotlib = pytest.importorskip('matplotlib')
    matplotlib.use('Agg')
    plt = pytest.importorskip('matplotlib.pyplot')

    coords = np.array([
        [0.0, 0.0],   # Group A: B Cell
        [2.0, 1.0],   # Group A: Macrophage
        [4.0, 3.0],   # Group A: T Cell
        [2.2, 1.1],   # Group B: Macrophage ONLY (missing B Cell & T Cell!)
    ])
    obs = pd.DataFrame({
        'Group': ['A', 'A', 'A', 'B'],
        'cell_type': ['B Cell', 'Macrophage', 'T Cell', 'Macrophage'],
    }, index=['c0', 'c1', 'c2', 'c3']).astype('string')
    adata = ad.AnnData(X=np.ones((4, 2)), obs=obs)
    adata.obsm['X_umap'] = coords

    runner = _ArtifactRunner(plt)
    runner._plot_split_embedding(adata, 'umap', 'cell_type', 'Group', tmp_path / 'split', on_data=False)
    fig = runner.saved_figures[-1]
    try:
        ax_a, ax_b = fig.axes[0], fig.axes[1]
        # Identical xlim/ylim across panels
        assert ax_a.get_xlim() == pytest.approx(ax_b.get_xlim())
        assert ax_a.get_ylim() == pytest.approx(ax_b.get_ylim())

        # Macrophage color in Group B matches Macrophage color in Group A
        colors_a = {col.get_label(): tuple(col.get_facecolors()[0][:3]) for col in ax_a.collections}
        colors_b = {col.get_label(): tuple(col.get_facecolors()[0][:3]) for col in ax_b.collections}
        assert 'Macrophage' in colors_a and 'Macrophage' in colors_b
        assert colors_a['Macrophage'] == pytest.approx(colors_b['Macrophage'])

        # Rightmost legend includes ALL 3 global cell types even though Group B only has Macrophage
        legend = ax_b.get_legend()
        assert legend is not None
        legend_labels = [text.get_text() for text in legend.get_texts()]
        assert legend_labels == ['B Cell', 'Macrophage', 'T Cell']
    finally:
        plt.close(fig)


# ---------------------------------------------------------------------------
# P1 #9 & #10: cell_annotation.py stale result.h5ad guard + manual genes preserved
# ---------------------------------------------------------------------------


def _make_annotation_runner(tmp_path):
    class AnnotationStepRunner(CellAnnotationMixin, ScanpyCellAnnotationStepMixin):
        def __init__(self, root: Path):
            self.output_root = root
            self.pipeline = SimpleNamespace(species='human', id=1, metadata_json={})
            self.read_paths = []
            self.dotplot_calls = []
            self.logs = []

        _scanpy = staticmethod(lambda: SimpleNamespace())
        _pandas = staticmethod(lambda: pd)
        _pyplot = staticmethod(lambda: SimpleNamespace(close=lambda *_: None))
        _numpy = staticmethod(lambda: np)

        def _log(self, msg: str) -> None:
            self.logs.append(msg)

        def _logs(self, _step: str) -> list[str]:
            return self.logs

        def _annotation_result_h5ad_path(self) -> Path:
            return self.output_root / '06-Cell_type_annotation/result.h5ad'

        def _step_dir(self, _step: str) -> Path:
            d = self.output_root / '06-Cell_type_annotation'
            d.mkdir(parents=True, exist_ok=True)
            return d

        def _standardize_sample_group_obs(self, _adata) -> None:
            pass

        def _sample_col(self, _adata) -> str:
            return 'Sample'

        def _group_col(self, _adata) -> str:
            return 'Group'

        def _saved_cluster_params(self, _default):
            return {'active_cluster_key': 'leiden_1.0'}

        def _cluster_key(self, _params, adata) -> str:
            return 'leiden_1.0' if 'leiden_1.0' in adata.obs else 'leiden_0.5'

        def _file_url(self, path: str) -> str:
            return path

        def _file_item(self, name: str, path: str) -> dict[str, str]:
            return {'name': name, 'path': path}

        def _table(self, df):
            return {'columns': list(df.columns), 'data': df.to_dict('records')}

        def _write_h5ad(self, _adata, _path) -> None:
            pass

        def _write_parameters_snapshot(self, *_args, **_kwargs) -> None:
            pass

        def _plot_embedding(self, *_args, **_kwargs) -> None:
            pass

        def _plot_split_embedding(self, *_args, **_kwargs) -> None:
            pass

        def _plot_embedding_grid(self, *_args, **_kwargs) -> None:
            pass

        def _plot_celltype_proportion(self, *_args, **_kwargs) -> None:
            pass

        def _plot_marker_expression_dotplot(self, adata, genes_by_cell_type, groupby_key, path, use_raw=True):
            self.dotplot_calls.append((dict(genes_by_cell_type), groupby_key))

    return AnnotationStepRunner(tmp_path)


def test_cell_annotation_ignores_stale_result_h5ad_and_preserves_manual_genes(tmp_path):
    runner = _make_annotation_runner(tmp_path)
    cluster_dir = tmp_path / '04-Dimension_reduction_cluster'
    annot_dir = tmp_path / '06-Cell_type_annotation'
    cluster_dir.mkdir(parents=True)
    annot_dir.mkdir(parents=True)
    cluster_file = cluster_dir / 'cluster.h5ad'
    result_file = annot_dir / 'result.h5ad'
    result_file.write_bytes(b'old')
    cluster_file.write_bytes(b'new')
    # Make result.h5ad strictly older than cluster.h5ad
    os.utime(result_file, (1000, 1000))
    os.utime(cluster_file, (2000, 2000))

    class _NamedMatrix(Matrix):
        def __getitem__(self, keys):
            rows, columns = keys if isinstance(keys, tuple) else (keys, slice(None))
            if isinstance(columns, list) and columns and isinstance(columns[0], str):
                columns = self.var.index.get_indexer(columns)
            return super().__getitem__((rows, columns))

    fresh_adata = _NamedMatrix(cells=4, genes=4)
    fresh_adata.var = pd.DataFrame(index=['CD3D', 'CD3E', 'CD3G', 'EPCAM'])
    fresh_adata.obs['leiden_1.0'] = pd.Categorical(['0', '0', '1', '1'])
    fresh_adata.obsm['X_umap'] = np.zeros((4, 2))

    def fake_read(rel_path: str):
        runner.read_paths.append(rel_path)
        return fresh_adata.copy()

    runner._read_h5ad = fake_read

    res = runner.run_cell_annotation({
        'annotation_action': 'plot_marker_expression',
        'marker_cell_types': ['T Cell'],
        'gene_expression_genes': ['EPCAM'],
    })

    # Must ignore stale result.h5ad and load fresh cluster.h5ad
    assert runner.read_paths == ['04-Dimension_reduction_cluster/cluster.h5ad']
    assert res.result_data['annotation_completed'] is False
    # Both preset T Cell genes AND manual EPCAM must be plotted together
    assert len(runner.dotplot_calls) == 1
    plotted_groups, groupby = runner.dotplot_calls[0]
    assert groupby == 'leiden_1.0'
    assert plotted_groups['T Cell'] == ['CD3D', 'CD3E', 'CD3G']
    assert plotted_groups['Custom'] == ['EPCAM']


# ---------------------------------------------------------------------------
# P1 #12: marker.py single-cluster guard + heatmap downsampling & sequential colormap
# ---------------------------------------------------------------------------


def test_marker_rejects_single_cluster_and_downsamples_heatmap_with_viridis(tmp_path):
    single_cluster = Matrix(cells=10, genes=5)
    single_cluster.obs['leiden_0.5'] = pd.Categorical(['0'] * 10)

    class SingleClusterRunner(ScanpyMarkerStepMixin):
        _scanpy = staticmethod(lambda: SimpleNamespace())
        _pandas = staticmethod(lambda: pd)
        _pyplot = staticmethod(lambda: SimpleNamespace(close=lambda *_: None))
        _log = lambda self, _m: None
        _read_h5ad = lambda self, _p: single_cluster
        _step_dir = lambda self, _s: tmp_path
        _cluster_key = lambda self, _p, _a: 'leiden_0.5'

    with pytest.raises(ScPipelineRunnerError, match='仅包含 1 个亚群'):
        SingleClusterRunner().run_marker_gene({})

    # Verify heatmap downsampling caps large clusters at 200 cells/group and uses sequential cmap
    big = Matrix(cells=600, genes=5)
    big.obs['leiden_0.5'] = pd.Categorical(['0'] * 350 + ['1'] * 250)
    captured = {}

    class FakeSc:
        class pl:
            @staticmethod
            def rank_genes_groups_dotplot(adata, **kwargs):
                captured['dotplot_n'] = adata.n_obs

            @staticmethod
            def rank_genes_groups_heatmap(adata, **kwargs):
                captured['heatmap_n'] = adata.n_obs
                captured['heatmap_kwargs'] = kwargs

    class PlotRunner(ScanpyMarkerStepMixin):
        _log = lambda self, _m: None
        _save_fig = lambda self, *_, **__: None

    PlotRunner()._plot_rank_genes_summary(
        FakeSc(), object(), big, tmp_path, min_logfoldchange=1.0, cluster_key='leiden_0.5',
    )
    assert captured['dotplot_n'] == 600
    assert captured['heatmap_n'] == 400  # 200 per cluster
    assert captured['heatmap_kwargs']['cmap'] == 'viridis'
    assert 'values_to_plot' not in captured['heatmap_kwargs']
