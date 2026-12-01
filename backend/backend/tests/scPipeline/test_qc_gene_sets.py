import pytest

from backend.app.scPipeline.service.common import ScPipelineRunnerError
from backend.app.scPipeline.service.steps.qc import ScanpyQCStepMixin


def test_normalize_qc_gene_sets_deduplicates_genes_case_insensitively():
    result = ScanpyQCStepMixin._normalize_qc_gene_sets([
        {
            'key': 'erythrocyte',
            'name': '红细胞基因',
            'genes': 'HBA1, hba1\nHBB',
        }
    ])

    assert result == [{
        'key': 'erythrocyte',
        'name': '红细胞基因',
        'genes': ['HBA1', 'HBB'],
    }]


@pytest.mark.parametrize('raw_sets', [
    [{'key': 'mt', 'name': 'Reserved', 'genes': ['MT-ND1']}],
    [{'key': 'invalid-key', 'name': 'Invalid', 'genes': ['A']}],
    [{'key': 'empty', 'name': 'Empty', 'genes': []}],
])
def test_normalize_qc_gene_sets_rejects_invalid_configuration(raw_sets):
    with pytest.raises(ScPipelineRunnerError):
        ScanpyQCStepMixin._normalize_qc_gene_sets(raw_sets)


def test_normalize_gene_set_filters_validates_and_preserves_rules():
    result = ScanpyQCStepMixin._normalize_gene_set_filters([
        {'key': 'erythrocyte', 'enabled': True, 'max_pct': '25'},
        {'key': 'stress', 'enabled': False, 'max_pct': 15},
    ])

    assert result == [
        {'key': 'erythrocyte', 'enabled': True, 'max_pct': 25.0},
        {'key': 'stress', 'enabled': False, 'max_pct': 15.0},
    ]


def test_read_uns_json_list_decodes_h5ad_safe_json_metadata():
    class FakeAnnData:
        uns = {
            'qc_gene_sets_config_json': '[{"key":"erythrocyte","name":"红细胞","genes":["HBA1"]}]'
        }

    assert ScanpyQCStepMixin._read_uns_json_list(
        FakeAnnData(),
        json_key='qc_gene_sets_config_json',
        legacy_key='qc_gene_sets_config',
        label='自定义 QC 基因集',
    ) == [{'key': 'erythrocyte', 'name': '红细胞', 'genes': ['HBA1']}]


def test_scrublet_retry_components_uses_arpack_safe_dimension() -> None:
    error = ValueError(
        "n_components=20 must be between 1 and min(n_samples, n_features)=13 with svd_solver='arpack'"
    )

    assert ScanpyQCStepMixin._scrublet_retry_components(20, error) == 12


def test_scrublet_retry_components_ignores_unrelated_errors() -> None:
    assert ScanpyQCStepMixin._scrublet_retry_components(20, ValueError('bad matrix')) is None


def test_export_per_sample_qc_reuses_global_outputs_for_single_sample(tmp_path) -> None:
    class SingleSampleQCRunner(ScanpyQCStepMixin):
        def __init__(self) -> None:
            self.plot_calls = 0

        def _log(self, _message: str) -> None:
            pass

        def _validate_sample_label(self, _label: str) -> None:
            pass

        def _plot_qc(self, _adata, _out_dir, _prefix: str) -> None:
            self.plot_calls += 1

    class FakeSampleCol:
        @staticmethod
        def drop_duplicates():
            class _Dup:
                @staticmethod
                def tolist():
                    return ['S1']

            return _Dup()

    class FakeAdata:
        obs = {'Sample': FakeSampleCol()}

    out_dir = tmp_path / '02-Data_QC'
    out_dir.mkdir()
    (out_dir / 'orig_nCount_nFeature_voilon.png').write_bytes(b'violin')
    (out_dir / 'orig_nCount_nFeature_scatter.png').write_bytes(b'scatter')
    (out_dir / 'all_cell_features_raw.xls').write_text('cell\tcount\n', encoding='utf-8')

    runner = SingleSampleQCRunner()
    runner._export_per_sample_qc(
        FakeAdata(),
        'Sample',
        out_dir,
        plot_prefix='orig_nCount_nFeature',
        global_table_name='all_cell_features_raw.xls',
        sample_table_name='cell_features_raw.xls',
    )

    assert runner.plot_calls == 0
    assert (out_dir / 'S1' / 'orig_nCount_nFeature_voilon.png').read_bytes() == b'violin'
    assert (out_dir / 'S1' / 'orig_nCount_nFeature_scatter.png').read_bytes() == b'scatter'
    assert (out_dir / 'S1' / 'cell_features_raw.xls').read_text(encoding='utf-8') == 'cell\tcount\n'
