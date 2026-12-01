import pytest

from backend.app.scPipeline.service.source_project_service import SourceProjectService


@pytest.mark.parametrize('gene_file', ['features.tsv', 'genes.tsv'])
@pytest.mark.parametrize('suffix', ['', '.gz'])
def test_source_inspection_accepts_supported_matrix_formats(tmp_path, gene_file, suffix):
    sample = tmp_path / 'Sample1'
    matrix_dir = sample / 'outs' / 'filtered_feature_bc_matrix'
    matrix_dir.mkdir(parents=True)
    for filename in ('barcodes.tsv', gene_file, 'matrix.mtx'):
        (matrix_dir / (filename + suffix)).touch()
    result = SourceProjectService().inspect_sample(sample, platform='10x')
    assert result['valid'] is True
    assert result['missing_files'] == []
    assert result['matrix_path'] == str(matrix_dir)


def test_project_exposes_reason_for_excluded_sample(tmp_path, monkeypatch):
    project = tmp_path / 'Project1'
    valid = project / 'Good' / 'outs' / 'filtered_feature_bc_matrix'
    invalid = project / 'Incomplete' / 'outs' / 'filtered_feature_bc_matrix'
    valid.mkdir(parents=True)
    invalid.mkdir(parents=True)
    for filename in ('barcodes.tsv', 'features.tsv', 'matrix.mtx'):
        (valid / filename).touch()
    (invalid / 'matrix.mtx').touch()
    monkeypatch.setattr(SourceProjectService, 'data_root', property(lambda self: tmp_path))
    result = SourceProjectService().inspect_project('Project1', platform='10x')
    assert [sample['sample'] for sample in result['samples']] == ['Good']
    excluded = result['excluded_samples']
    assert len(excluded) == 1
    assert excluded[0]['sample'] == 'Incomplete'
    assert 'barcodes' in excluded[0]['error']
