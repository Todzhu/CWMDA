import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import HTTPException

from backend.app.cloudTools.api.v1 import execute
from backend.app.cloudTools.schema.analysis_task import ExecuteToolRequest
from backend.app.cloudTools.service import knockout_preflight as service
from backend.common.exception import errors


def tool():
    return SimpleNamespace(
        status=1, script_path='scRNA/scTenifoldKnk/scripts/scTenifoldKnk.R',
        env_type='system', env_config={}, runner_type='r_script',
        input_schema={'files': [{'key': 'input', 'required': True}]},
        param_schema={'properties': {
            'ko_gene': {'type': 'string', 'required': True},
            'min_cells': {'type': 'integer', 'minimum': 1, 'maximum': 10000},
        }},
    )


@pytest.fixture(autouse=True)
def clear_cache(monkeypatch):
    service._cache.clear()
    monkeypatch.setattr(service, '_slots', asyncio.Semaphore(2))
    yield
    service._cache.clear()


@pytest.mark.anyio
async def test_failed_preflight_never_creates_or_queues_a_task(tmp_path, monkeypatch):
    monkeypatch.setattr(execute, 'MEDIAN_DIR', tmp_path)
    monkeypatch.setattr(execute.cloud_tool_dao, 'get', AsyncMock(return_value=tool()))
    resolver = AsyncMock(return_value=tmp_path / 'input.rds')
    monkeypatch.setattr(execute, '_resolve_preview_path', resolver)
    checked = {'passed': False, 'code': 'insufficient_expression', 'message': 'MMP17：5/595，至少需要10'}
    monkeypatch.setattr(execute, 'check_knockout_input', AsyncMock(return_value=checked))
    enqueue = Mock()
    monkeypatch.setattr(execute.run_r_script, 'delay', enqueue)
    body = ExecuteToolRequest(file_urls={'input': '/api/v1/sys/my-data/download/9'}, params={'ko_gene': 'MMP17'})
    with pytest.raises(errors.RequestError, match='5/595') as caught:
        await execute.execute_tool(None, SimpleNamespace(user=SimpleNamespace(id=7)), 2, body)
    assert caught.value.data['preflight'] == checked
    resolver.assert_awaited_once_with(None, user_id=7, file_url=body.file_urls['input'])
    enqueue.assert_not_called()
    assert not list(tmp_path.iterdir())


@pytest.mark.anyio
async def test_file_ownership_is_checked_before_running_r(monkeypatch):
    monkeypatch.setattr(execute.cloud_tool_dao, 'get', AsyncMock(return_value=tool()))
    monkeypatch.setattr(execute, '_resolve_preview_path', AsyncMock(side_effect=HTTPException(404, '文件不存在')))
    check = AsyncMock()
    monkeypatch.setattr(execute, 'check_knockout_input', check)
    with pytest.raises(HTTPException):
        await execute.preflight_tool(None, SimpleNamespace(user=SimpleNamespace(id=7)), 2,
                                     ExecuteToolRequest(files={'input': 99}, params={'ko_gene': 'LYZ'}))
    check.assert_not_awaited()


@pytest.mark.anyio
async def test_successful_check_uses_real_file_id_without_creating_tasks(monkeypatch):
    monkeypatch.setattr(execute.cloud_tool_dao, 'get', AsyncMock(return_value=tool()))
    resolver = AsyncMock(return_value=Path('/owned/sample.rds'))
    monkeypatch.setattr(execute, '_resolve_preview_path', resolver)
    checked = {'passed': True, 'gene': 'LYZ', 'expressing_cells': 363, 'n_cells': 595}
    monkeypatch.setattr(execute, 'check_knockout_input', AsyncMock(return_value=checked))
    response = await execute.preflight_tool(None, SimpleNamespace(user=SimpleNamespace(id=7)), 2,
                                            ExecuteToolRequest(files={'input': 9}, params={'ko_gene': 'LYZ'}))
    assert response.data == checked
    resolver.assert_awaited_once_with(None, user_id=7, file_url='/api/v1/sys/my-data/download/9')


@pytest.mark.anyio
async def test_cache_is_invalidated_by_file_parameters_and_user(tmp_path, monkeypatch):
    data = tmp_path / 'counts.rds'; data.write_bytes(b'original')
    processes = []

    async def spawn(*command, **kwargs):
        output = Path(command[command.index('--outdir') + 1])
        result = {'passed': True, 'code': 'ready', 'gene': command[command.index('--ko_gene') + 1]}
        (output / 'preflight.json').write_text(json.dumps(result))
        process = SimpleNamespace(returncode=0, communicate=AsyncMock(return_value=(None, b'')))
        processes.append(process)
        assert kwargs['env']['OPENBLAS_NUM_THREADS'] == '1'
        return process

    monkeypatch.setattr(service.asyncio, 'create_subprocess_exec', spawn)
    for _ in range(2):
        await service.check_knockout_input(tool(), data, {'ko_gene': 'LYZ'}, user_id=7)
    assert len(processes) == 1
    data.write_bytes(b'changed-file')
    await service.check_knockout_input(tool(), data, {'ko_gene': 'LYZ'}, user_id=7)
    await service.check_knockout_input(tool(), data, {'ko_gene': 'MMP17'}, user_id=7)
    await service.check_knockout_input(tool(), data, {'ko_gene': 'LYZ'}, user_id=8)
    assert len(processes) == 4


@pytest.mark.anyio
async def test_file_changed_during_check_cannot_receive_a_stale_pass(tmp_path, monkeypatch):
    data = tmp_path / 'counts.rds'
    data.write_bytes(b'original')

    async def spawn(*command, **kwargs):
        output = Path(command[command.index('--outdir') + 1])
        (output / 'preflight.json').write_text(json.dumps({'passed': True}))
        data.write_bytes(b'a-different-input')
        return SimpleNamespace(returncode=0, communicate=AsyncMock(return_value=(None, b'')))

    monkeypatch.setattr(service.asyncio, 'create_subprocess_exec', spawn)
    with pytest.raises(errors.RequestError, match='发生变化'):
        await service.check_knockout_input(tool(), data, {'ko_gene': 'LYZ'}, user_id=7)
    assert not service._cache


@pytest.mark.anyio
@pytest.mark.parametrize('failure', [asyncio.TimeoutError, asyncio.CancelledError])
async def test_timeout_and_cancellation_reap_r_subprocess(tmp_path, monkeypatch, failure):
    data = tmp_path / 'counts.rds'; data.write_bytes(b'data')
    process = SimpleNamespace(pid=123456, returncode=None,
                              communicate=AsyncMock(side_effect=failure), wait=AsyncMock())
    monkeypatch.setattr(service.asyncio, 'create_subprocess_exec', AsyncMock(return_value=process))
    kill = Mock()
    monkeypatch.setattr(service.os, 'killpg', kill)
    expected = errors.ServerError if failure is asyncio.TimeoutError else asyncio.CancelledError
    with pytest.raises(expected):
        await service.check_knockout_input(tool(), data, {'ko_gene': 'LYZ'}, user_id=7)
    kill.assert_called_once()
    process.wait.assert_awaited_once()
    assert not service._cache
