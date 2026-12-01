import json

import pytest

from backend.app.reporting.single_cell_qc.fastp_result import aggregate_fastp_results, load_fastp_result
from backend.common.storage import get_report_templates_root


def _fastp_fixture():
    path = get_report_templates_root() / 'RNAseq' / 'report' / '01.data_clean' / 'fastp' / 'OE_1_fastp.json'
    if not path.is_file():
        pytest.skip(f'External fastp fixture not present at {path}')
    return path


def test_normalizes_real_fastp_json_metrics_and_r1_r2_curves() -> None:
    result = load_fastp_result(_fastp_fixture())

    assert result['raw']['reads'] == 6_000_000
    assert result['clean']['reads'] == 5_954_836
    assert result['filtering']['low_quality_reads'] == 43_824
    assert result['adapter']['trimmed_reads'] == 148_509
    assert result['raw']['read1_mean_length'] == 151
    assert result['clean']['read2_mean_length'] > 0
    assert result['adapter']['trimmed_read_rate'] == 148_509 / 6_000_000
    assert result['correction']['corrected_reads'] >= 0
    assert result['duplication_rate'] >= 0
    assert result['insert_size_peak'] >= 0
    assert result['raw']['q30_rate'] == 864_931_403 / 906_000_000
    assert result['reads']['read1']['raw']['quality']
    assert result['reads']['read2']['clean']['base_content']['N']


def test_project_rates_are_weighted_by_bases_not_sample_percentages() -> None:
    one = load_fastp_result(_fastp_fixture())
    two = json.loads(json.dumps(one))
    two['raw'].update(bases=100, q20_bases=50, q30_bases=25, gc_rate=0.25)
    two['clean'].update(bases=50, q20_bases=40, q30_bases=30, gc_rate=0.4)

    result = aggregate_fastp_results([one, two])

    assert result['raw']['q30_rate'] == (one['raw']['q30_bases'] + 25) / (one['raw']['bases'] + 100)
    assert result['raw']['gc_rate'] == (one['raw']['gc_rate'] * one['raw']['bases'] + 25) / (
        one['raw']['bases'] + 100
    )
    assert result['adapter']['trimmed_read_rate'] == result['adapter']['trimmed_reads'] / result['raw']['reads']
    assert result['correction']['corrected_read_rate'] == (
        result['correction']['corrected_reads'] / result['raw']['reads']
    )
