from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.app.cloudTools.api.v1 import execute
from backend.app.cloudTools.schema.analysis_task import ExecuteToolRequest
from backend.app.cloudTools.service.tool_arguments import validate_input_files, validate_tool_arguments
from backend.app.task.tasks.r_script_runner import build_command
from backend.common.exception import errors


def tool():
    return SimpleNamespace(
        status=1,
        env_type='system', env_config={}, runner_type='python',
        input_schema={'files': [{'key': 'input'}]},
        param_schema={'properties': {
            'input': {'type': 'string'},
            'ncores': {'type': 'integer', 'minimum': 1, 'maximum': 8},
            'mode': {'type': 'string', 'enum': ['auto', 'manual']},
        }},
    )


@pytest.mark.parametrize('params', [
    {'input': '/other-user/data'}, {'outdir': '/other-user/output'}, {'unknown': 'x'},
    {'ncores': 9}, {'ncores': True}, {'ncores': 'nan'}, {'ncores': 1.5}, {'mode': 'invalid'},
])
def test_script_arguments_reject_path_overrides_and_invalid_parameters(params):
    with pytest.raises(ValueError):
        build_command(tool(), '/tools/run.py', {'input': '/owned/data'}, params, '/owned/output')


def test_legacy_schema_and_numeric_string_defaults_remain_supported():
    configured = tool()
    configured.param_schema = {'properties': [{'key': 'ncores', 'type': 'integer', 'minimum': 1}]}
    validate_tool_arguments(configured, {'input': '/owned/data'}, {'ncores': '4'})


def test_required_and_conditional_parameters_are_enforced_with_defaults():
    configured = tool()
    configured.param_schema = {'properties': {
        'gene': {'type': 'string', 'required': True},
        'column': {'type': 'string'},
        'celltype': {'type': 'string', 'required_when': 'column'},
        'species': {'type': 'string', 'required': True, 'default': 'human'},
    }}
    for params in [{}, {'gene': ' '}, {'gene': 'TP53', 'column': 'celltype'}]:
        with pytest.raises(ValueError, match='必填'):
            validate_tool_arguments(configured, {}, params)
    validate_tool_arguments(configured, {}, {'gene': 'TP53'})
    validate_tool_arguments(configured, {}, {'gene': 'TP53', 'column': 'celltype', 'celltype': 'B'})


@pytest.mark.anyio
async def test_execute_rejects_overrides_before_creating_task_files(tmp_path, monkeypatch):
    monkeypatch.setattr(execute, 'MEDIAN_DIR', tmp_path)
    monkeypatch.setattr(execute.cloud_tool_dao, 'get', AsyncMock(return_value=tool()))
    request = SimpleNamespace(user=SimpleNamespace(id=7))
    with pytest.raises(errors.RequestError, match='不允许的分析参数'):
        await execute.execute_tool(None, request, 1, ExecuteToolRequest(files={'input': 3}, params={'input': '/unowned/data'}))
    assert not list(tmp_path.iterdir())


@pytest.mark.anyio
async def test_binary_slot_rejects_edited_table_before_queuing(tmp_path, monkeypatch):
    configured = tool()
    configured.script_path = 'scRNA/gsva/run_gsva.R'
    configured.input_schema = {'files': [{'key': 'input', 'required': True, 'extensions': '.qs,.rds'}]}
    monkeypatch.setattr(execute, 'MEDIAN_DIR', tmp_path)
    monkeypatch.setattr(execute.cloud_tool_dao, 'get', AsyncMock(return_value=configured))
    request = SimpleNamespace(user=SimpleNamespace(id=7))
    with pytest.raises(errors.RequestError, match=r'需要 .qs, .rds'):
        await execute.execute_tool(None, request, 8, ExecuteToolRequest(file_contents={'input': 'a,b'}))
    assert not any((tmp_path / '7/tasks').iterdir())


def test_edited_tsv_and_case_insensitive_platform_files_remain_valid():
    schema = [{'key': 'groups', 'extensions': ['.tsv']}, {'key': 'input', 'extensions': '.rds'}]
    validate_input_files(schema, {'groups': 'temp/group.csv', 'input': 'my/input.RDS'}, edited_tables={'groups'})
