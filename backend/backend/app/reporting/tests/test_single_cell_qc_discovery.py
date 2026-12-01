import gzip
import os

from pathlib import Path

import pytest

from backend.app.reporting.single_cell_qc.discovery import FastqDiscoveryError, SingleCellRawDataLocator


def write_fastq(path: Path, *, read: int, length: int = 20, name: str = 'read-1') -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = f'@{name} {read}:N:0:INDEX\n{"A" * length}\n+\n{"I" * length}\n'
    if path.name.endswith('.gz'):
        with gzip.open(path, 'wt', encoding='ascii') as handle:
            handle.write(content)
    else:
        path.write_text(content, encoding='ascii')


def build_project(tmp_path: Path, project_no: str = 'SC2601050075') -> tuple[SingleCellRawDataLocator, Path]:
    root = tmp_path / 'rawdata'
    project = root / 'rawdata-sc-2026' / project_no
    project.mkdir(parents=True)
    return SingleCellRawDataLocator(root), project


def test_locates_exact_project_across_year_roots(tmp_path: Path) -> None:
    locator, project = build_project(tmp_path)

    located = locator.locate_project('SC2601050075')

    assert located.path == project.resolve()
    assert located.to_public_dict() == {
        'project_no': 'SC2601050075',
        'sample_count': 0,
        'valid_sample_count': 0,
        'total_size': 0,
    }


@pytest.mark.parametrize('project_no', ['', '.', '..', '../SC1', 'SC/1', 'SC\\1', 'SC\n1'])
def test_rejects_unsafe_project_numbers(tmp_path: Path, project_no: str) -> None:
    locator, _project = build_project(tmp_path)

    with pytest.raises(FastqDiscoveryError, match='项目编号不合法'):
        locator.locate_project(project_no)


def test_rejects_duplicate_project_in_multiple_years(tmp_path: Path) -> None:
    locator, _project = build_project(tmp_path)
    (tmp_path / 'rawdata' / 'rawdata-sc-2025' / 'SC2601050075').mkdir(parents=True)

    with pytest.raises(FastqDiscoveryError, match='多个'):
        locator.locate_project('SC2601050075')


def test_discovers_sample_folder_as_id_and_pairs_lanes_stably(tmp_path: Path) -> None:
    locator, project = build_project(tmp_path)
    sample = project / 'Asthma003'
    write_fastq(sample / 'Asthma003_S1_L002_R2_001.fastq.gz', read=2, length=151)
    write_fastq(sample / 'Asthma003_S1_L001_R1_001.fastq.gz', read=1, length=150)
    write_fastq(sample / 'Asthma003_S1_L002_R1_001.fastq.gz', read=1, length=151)
    write_fastq(sample / 'Asthma003_S1_L001_R2_001.fastq.gz', read=2, length=150)
    (sample / 'Asthma003_R1.fastq.gz.md5.txt').write_text('ignored', encoding='utf-8')

    result = locator.discover_samples(locator.locate_project('SC2601050075'))[0]

    assert result.sample_id == 'Asthma003'
    assert result.valid is True
    assert result.pair_count == 2
    assert [pair.lane for pair in result.pairs] == ['L001', 'L002']
    assert result.r1_read_lengths == (150, 151)
    assert result.r2_read_lengths == (150, 151)
    public = result.to_public_dict()
    assert 'path' not in public
    assert '/rawdata/' not in str(public)


def test_marks_missing_mate_invalid_without_hiding_other_samples(tmp_path: Path) -> None:
    locator, project = build_project(tmp_path)
    write_fastq(project / 'BadSample' / 'bad_L001_R1_001.fastq.gz', read=1)
    write_fastq(project / 'GoodSample' / 'good_L001_R1_001.fastq.gz', read=1)
    write_fastq(project / 'GoodSample' / 'good_L001_R2_001.fastq.gz', read=2)

    results = locator.discover_samples(locator.locate_project('SC2601050075'))

    assert [item.sample_id for item in results] == ['BadSample', 'GoodSample']
    assert results[0].valid is False
    assert '缺少 R2' in results[0].errors[0]
    assert results[1].valid is True


def test_marks_mismatched_read_names_invalid(tmp_path: Path) -> None:
    locator, project = build_project(tmp_path)
    write_fastq(project / 'Sample' / 'sample_R1.fastq', read=1, name='read-one')
    write_fastq(project / 'Sample' / 'sample_R2.fastq', read=2, name='read-two')

    result = locator.discover_samples(locator.locate_project('SC2601050075'))[0]

    assert result.valid is False
    assert any('Read 名称不一致' in error for error in result.errors)


def test_rejects_fastq_symlink_outside_allowed_root(tmp_path: Path) -> None:
    locator, project = build_project(tmp_path)
    outside = tmp_path / 'outside_R1.fastq'
    write_fastq(outside, read=1)
    sample = project / 'Sample'
    sample.mkdir()
    os.symlink(outside, sample / 'sample_R1.fastq')
    write_fastq(sample / 'sample_R2.fastq', read=2)

    result = locator.discover_samples(locator.locate_project('SC2601050075'))[0]

    assert result.valid is False
    assert any('越出允许目录' in error for error in result.errors)


def test_snapshot_detects_size_or_mtime_change(tmp_path: Path) -> None:
    locator, project = build_project(tmp_path)
    r1 = project / 'Sample' / 'sample_R1.fastq'
    write_fastq(r1, read=1)
    write_fastq(project / 'Sample' / 'sample_R2.fastq', read=2)
    result = locator.discover_samples(locator.locate_project('SC2601050075'))[0]

    r1.write_text(r1.read_text(encoding='ascii') + '\n', encoding='ascii')

    with pytest.raises(FastqDiscoveryError, match='发生变化'):
        result.pairs[0].r1.validate_unchanged()


def test_lists_projects_without_exposing_paths(tmp_path: Path) -> None:
    locator, _project = build_project(tmp_path)
    (tmp_path / 'rawdata' / 'rawdata-sc-2025' / 'SC2501010001').mkdir(parents=True)

    projects = locator.list_projects(keyword='SC2', limit=10)

    assert {item['project_no'] for item in projects} == {'SC2501010001', 'SC2601050075'}
    assert all(set(item) == {'project_no'} for item in projects)
