import argparse
import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest
from pydantic import ValidationError

from backend.app.reporting.schema.reporting import ReportJobCreate
from backend.app.reporting.schema.single_cell_qc import SingleCellQcJobCreate
from backend.common.storage import get_report_templates_root


def _load_template_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_report_job_create_rejects_unsafe_identifiers() -> None:
    base = {
        'project_type': 'rnaseq',
        'project_name': 'Demo Study',
        'project_id': 'PRJ-001',
        'client_org': 'Demo Lab',
        'client_name': 'Alice',
        'case_name': 'Treat',
        'n_case': 3,
        'control_name': 'Ctrl',
        'n_control': 3,
    }
    valid = ReportJobCreate.model_validate(base)
    assert valid.project_id == 'PRJ-001'

    for bad_field, bad_value in [
        ('project_id', '-bad'),
        ('case_name', '../evil'),
        ('control_name', '<script>alert(1)</script>'),
        ('case_name', 'a/b'),
        ('project_id', 'ok\x00bad'),
    ]:
        with pytest.raises(ValidationError):
            ReportJobCreate.model_validate({**base, bad_field: bad_value})


def test_single_cell_qc_schema_allows_hyphenated_project_no() -> None:
    model = SingleCellQcJobCreate.model_validate({
        'main_project_no': 'DZQD-2025-SC01',
        'report_no': 'BZ20260325-002',
        'report_title': '单细胞转录组测序质控报告',
        'project_name': '项目A',
        'client_org': '单位A',
        'client_name': '张三',
        'species': '人',
        'platform': '10x Genomics',
        'selected_samples': ['S1'],
    })
    assert model.main_project_no == 'DZQD-2025-SC01'


def test_mock_report_html_and_json_escaping() -> None:
    templates_root = get_report_templates_root()
    metab_path = templates_root / 'Metabolism' / 'mock_report_generator.py'
    rna_path = templates_root / 'RNAseq' / 'mock_report_generator.py'
    if not metab_path.is_file() or not rna_path.is_file():
        pytest.skip(f'External mock_report templates not present at {templates_root}')

    metab_mod = _load_template_module('test_metab_mock_report_generator', metab_path)
    rna_mod = _load_template_module('test_rnaseq_mock_report_generator', rna_path)
    dataframe_to_datatable_payload = metab_mod.dataframe_to_datatable_payload
    metab_safe_json_dumps = metab_mod.safe_json_dumps
    replace_metadata_in_html = rna_mod.replace_metadata_in_html
    replace_sample_tokens = rna_mod.replace_sample_tokens

    sample_html = (
        '<meta name="author" content="项目名称：old" />\n'
        '<h4 class="author">项目名称：old</h4>\n'
        '<h4 class="author">项目编号：old</h4>\n'
        '<h4 class="author">客户姓名：old</h4>\n'
        '<h4 class="author">客户单位：old</h4>\n'
        '<h4 class="date">报告时间：old</h4>\n'
        '<p>SAMPLE_1</p>'
    )
    args = argparse.Namespace(
        project_name='<img src=x onerror=alert(1)>',
        project_id='ID" onclick="alert(1)',
        client_name='</h4 ><script>alert(1)</script>',
        client_org='Org & Co',
        report_date='2026-05-01',
    )
    rendered = replace_metadata_in_html(sample_html, args)
    rendered = replace_sample_tokens(rendered, {'SAMPLE_1': '<b>bad</b>'})
    assert '<script>' not in rendered
    assert '<img src=x' not in rendered
    assert '&lt;img src=x onerror=alert(1)&gt;' in rendered
    assert '&lt;b&gt;bad&lt;/b&gt;' in rendered

    df = pd.DataFrame({'<th_xss><script>': ['</script><script>alert(1)</script>']})
    payload = dataframe_to_datatable_payload({'x': {}}, df)
    assert '<script>' not in payload['x']['container']
    assert '&lt;th_xss&gt;&lt;script&gt;' in payload['x']['container']

    dumped = metab_safe_json_dumps(payload)
    assert '</script>' not in dumped
    assert json.loads(dumped.replace('<\\/', '</')) == payload
