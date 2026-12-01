from types import SimpleNamespace

import numpy as np
import pytest

from backend.app.scPipeline.service.common import ScPipelineRunnerError
from backend.app.scPipeline.service.steps.cluster import ScanpyClusterStepMixin


class FakeSeries:
    def nunique(self) -> int:
        return 2


class FakeAnnData:
    def __init__(self, pca: np.ndarray) -> None:
        self.n_obs = pca.shape[0]
        self.obsm = {'X_pca': pca}
        self.obs = {'Sample': FakeSeries()}


class HarmonyRunner(ScanpyClusterStepMixin):
    def __init__(self) -> None:
        self.neighbor_calls = []
        self.logs = []

    def _scanpy(self):
        def neighbors(adata, **kwargs) -> None:
            self.neighbor_calls.append((adata, kwargs))

        return SimpleNamespace(pp=SimpleNamespace(neighbors=neighbors))

    def _sample_col(self, _adata) -> str:
        return 'Sample'

    def _log(self, message: str) -> None:
        self.logs.append(message)


def test_orient_harmony_embedding_keeps_cells_by_components_matrix() -> None:
    corrected = np.arange(15).reshape(5, 3)

    result = ScanpyClusterStepMixin._orient_harmony_embedding(corrected, n_obs=5)

    np.testing.assert_array_equal(result, corrected)


def test_orient_harmony_embedding_transposes_legacy_components_by_cells_matrix() -> None:
    corrected = np.arange(15).reshape(3, 5)

    result = ScanpyClusterStepMixin._orient_harmony_embedding(corrected, n_obs=5)

    np.testing.assert_array_equal(result, corrected.T)


def test_orient_harmony_embedding_rejects_incompatible_shape() -> None:
    with pytest.raises(
        ScPipelineRunnerError,
        match=r'Harmony 返回矩阵形状 \(3, 4\).*细胞数 5',
    ):
        ScanpyClusterStepMixin._orient_harmony_embedding(
            np.zeros((3, 4)),
            n_obs=5,
        )


def test_apply_harmony_uses_harmonypy_directly_and_builds_neighbors(monkeypatch) -> None:
    pca = np.arange(25, dtype=float).reshape(5, 5)
    corrected = pca[:, :3] + 0.5
    adata = FakeAnnData(pca)
    runner = HarmonyRunner()
    captured = {}

    def run_harmony(data, obs, sample_col, **kwargs):
        captured.update(data=data, obs=obs, sample_col=sample_col, kwargs=kwargs)
        return SimpleNamespace(Z_corr=corrected)

    monkeypatch.setitem(
        __import__('sys').modules,
        'harmonypy',
        SimpleNamespace(run_harmony=run_harmony),
    )

    runner._apply_batch_effect(adata, 'harmony', n_pcs=3, n_neighbors=7)

    np.testing.assert_array_equal(captured['data'], pca[:, :3])
    assert captured['obs'] is adata.obs
    assert captured['sample_col'] == 'Sample'
    assert captured['kwargs'] == {'random_state': 0}
    np.testing.assert_array_equal(adata.obsm['X_pca_harmony'], corrected)
    assert runner.neighbor_calls == [
        (
            adata,
            {
                'use_rep': 'X_pca_harmony',
                'metric': 'cosine',
                'n_neighbors': 7,
                'n_pcs': 3,
            },
        )
    ]
