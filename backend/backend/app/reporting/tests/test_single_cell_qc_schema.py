import pytest
from pydantic import ValidationError

from backend.app.reporting.schema.single_cell_qc import SingleCellQcJobCreate


def valid_payload() -> dict:
    return {
        'main_project_no': 'SC2601050075',
        'report_no': 'BZ202603250002',
        'report_title': '单细胞转录组测序质控报告',
        'project_name': '11 个小鼠样本项目',
        'client_org': '浙江大学',
        'client_name': '张老师',
        'species': '小鼠',
        'platform': '10x Genomics',
        'selected_samples': ['Asthma003', 'Asthma004'],
    }


def test_create_schema_accepts_only_project_metadata_and_sample_ids() -> None:
    data = SingleCellQcJobCreate.model_validate(valid_payload())
    assert data.selected_samples == ['Asthma003', 'Asthma004']

    with pytest.raises(ValidationError):
        SingleCellQcJobCreate.model_validate({**valid_payload(), 'project_path': '/mnt/private'})


@pytest.mark.parametrize('samples', [[], ['Asthma003', 'Asthma003'], ['../Asthma003']])
def test_create_schema_requires_non_duplicate_safe_sample_ids(samples: list[str]) -> None:
    with pytest.raises(ValidationError):
        SingleCellQcJobCreate.model_validate({**valid_payload(), 'selected_samples': samples})
