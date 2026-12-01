from backend.app.projectInfo.service.lims_project_service import LimsProjectService


def test_merge_main_project_uses_non_empty_consensus_and_reports_conflicts() -> None:
    rows = [
        {
            'project_no': 'SC2601050075-01',
            'project_name': '10X mouse single cell',
            'customer_company': '',
            'project_contact_name': '张老师',
            'species_abb': 'mouse',
        },
        {
            'project_no': 'SC2601050075-02',
            'project_name': '10X mouse single cell',
            'customer_company': '浙江大学',
            'project_contact_name': '李老师',
            'species_abb': 'mouse',
        },
    ]

    merged = LimsProjectService.merge_main_project_rows('SC2601050075-03', rows)

    assert merged['main_project_no'] == 'SC2601050075'
    assert merged['matched_count'] == 2
    assert merged['fields']['client_org']['value'] == '浙江大学'
    assert merged['fields']['client_name'] == {
        'value': None,
        'candidates': ['张老师', '李老师'],
        'conflicted': True,
    }
    assert merged['fields']['platform']['value'] == '10x Genomics'


def test_merge_main_project_does_not_expose_child_project_numbers() -> None:
    merged = LimsProjectService.merge_main_project_rows(
        'SC2601050075',
        [{'project_no': 'SC2601050075-01', 'project_name': 'Project'}],
    )

    assert set(merged) == {'main_project_no', 'matched_count', 'fields'}
    assert 'project_no' not in merged['fields']
