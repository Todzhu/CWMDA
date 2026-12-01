import pytest

from backend.app.scPipeline.service.steps.marker import ScanpyMarkerStepMixin


@pytest.mark.parametrize('params,expected', [
    ({'logfc': 0, 'fdr': 0, 'pct': 0}, (0, 0, 0)),
    ({'rank_genes_groups_fc': 0, 'rank_genes_groups_pct': 0}, (0, 0.05, 0)),
    ({'logfc': 0, 'rank_genes_groups_fc': 2}, (0, 0.05, 0.25)),
    ({'logfc': None, 'rank_genes_groups_fc': 2}, (2, 0.05, 0.25)),
    ({}, (1, 0.05, 0.25)),
])
def test_marker_thresholds_preserve_zero_and_alias_precedence(params, expected):
    assert ScanpyMarkerStepMixin._marker_thresholds(params) == expected


@pytest.mark.parametrize('key,value', [('pct', 2), ('fdr', -1), ('logfc', float('nan')), ('logfc', True)])
def test_marker_thresholds_reject_invalid_values(key, value):
    with pytest.raises(ValueError):
        ScanpyMarkerStepMixin._marker_thresholds({key: value})


def test_plot_rank_genes_summary_uses_logfc_and_falls_back_when_empty(tmp_path):
    calls = []

    class FakePl:
        @staticmethod
        def rank_genes_groups_dotplot(_adata, **kwargs):
            calls.append(('dotplot', kwargs.get('min_logfoldchange')))
            if kwargs.get('min_logfoldchange') is not None:
                raise ValueError('No genes found')

        @staticmethod
        def rank_genes_groups_heatmap(_adata, **kwargs):
            calls.append(('heatmap', kwargs.get('min_logfoldchange')))

    class FakeSc:
        pl = FakePl()

    class DummyMarkerRunner(ScanpyMarkerStepMixin):
        def _log(self, _msg):
            pass

        def _save_fig(self, _plt, _path, **_kwargs):
            pass

    DummyMarkerRunner()._plot_rank_genes_summary(FakeSc(), object(), object(), tmp_path, min_logfoldchange=1.5)
    assert calls == [
        ('dotplot', 1.5),
        ('dotplot', None),
        ('heatmap', 1.5),
    ]
