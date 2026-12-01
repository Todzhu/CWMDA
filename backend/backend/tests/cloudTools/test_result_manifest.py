from backend.app.cloudTools.service.result_manifest import collect_result_manifest


def test_empty_significant_table_is_valid_but_missing_core_result_is_not(tmp_path):
    (tmp_path / 'significant.csv').write_text('gene,p.adj\n')
    (tmp_path / 'broken.rds').touch()
    result = collect_result_manifest(str(tmp_path), {
        'outputs': [
            {'path': 'significant.csv', 'required': True},
            {'path': 'broken.rds', 'required': True, 'visible': False},
            {'path': 'optional.png', 'visible': False},
        ],
        'required_any': [['single.rds', 'comparison.rds']],
    })
    assert result['missing_required'] == ['broken.rds', 'single.rds | comparison.rds']
    assert result['missing_optional'] == ['optional.png']
    (tmp_path / 'comparison.rds').write_bytes(b'result')
    assert collect_result_manifest(str(tmp_path), {'required_any': [['single.rds', 'comparison.rds']]})['missing_required'] == []
