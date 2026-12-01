from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from backend.app.cloudTools.api.v1 import cloud_tool, execute
from backend.app.task.tasks import r_script_runner


@pytest.mark.anyio
async def test_download_tool_example_blocks_scripts_and_configs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tools_dir = tmp_path / 'tools'
    (tools_dir / 'bulk' / 'volcano' / 'data').mkdir(parents=True)
    (tools_dir / 'bulk' / 'volcano' / 'scripts').mkdir(parents=True)
    (tools_dir / 'examples').mkdir(parents=True)

    data_csv = tools_dir / 'bulk' / 'volcano' / 'data' / 'example.csv'
    data_csv.write_text('a,b\n1,2\n', encoding='utf-8')
    uploaded_ex = tools_dir / 'examples' / 'abc_sample.csv'
    uploaded_ex.write_text('x,y\n3,4\n', encoding='utf-8')
    script_r = tools_dir / 'bulk' / 'volcano' / 'scripts' / 'run.R'
    script_r.write_text('print(1)\n', encoding='utf-8')
    config_json = tools_dir / 'bulk' / 'volcano' / 'volcano_tool_config.json'
    config_json.write_text('{}', encoding='utf-8')

    monkeypatch.setattr(cloud_tool, 'TOOLS_DIR', tools_dir)

    resp = await cloud_tool.download_tool_example('bulk/volcano/data/example.csv')
    assert 'access-control-allow-origin' not in {k.lower() for k in resp.headers}

    resp2 = await cloud_tool.download_tool_example('examples/abc_sample.csv')
    assert resp2.status_code == 200

    for blocked in [
        'bulk/volcano/scripts/run.R',
        'bulk/volcano/volcano_tool_config.json',
    ]:
        with pytest.raises(HTTPException) as exc_info:
            await cloud_tool.download_tool_example(blocked)
        assert exc_info.value.status_code == 403


def test_scan_task_files_includes_nested_and_excludes_logs(tmp_path: Path) -> None:
    (tmp_path / 'run.log').write_text('log', encoding='utf-8')
    (tmp_path / 'run_manifest.json').write_text('{}', encoding='utf-8')
    (tmp_path / 'volcano.png').write_bytes(b'png')
    nested = tmp_path / 'plots' / 'sub'
    nested.mkdir(parents=True)
    (nested / 'heatmap.pdf').write_bytes(b'pdf')

    files = execute._scan_task_files(tmp_path)
    assert [(item['name'], item['type']) for item in files] == [
        ('plots/sub/heatmap.pdf', 'pdf'),
        ('volcano.png', 'image'),
    ]


def test_r_script_runner_sanitizes_env_and_removes_privileged_default(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv('DATABASE_PASSWORD', 'supersecret')
    monkeypatch.setenv('REDIS_PASSWORD', 'redissecret')
    monkeypatch.setenv('MY_CUSTOM_TOKEN', 'tok')
    sanitized = r_script_runner._sanitized_subprocess_env()
    assert 'DATABASE_PASSWORD' not in sanitized
    assert 'REDIS_PASSWORD' not in sanitized
    assert 'MY_CUSTOM_TOKEN' not in sanitized
    assert sanitized['OMP_NUM_THREADS'] == '1'

    sif = tmp_path / 'env.sif'
    sif.write_bytes(b'sif')
    monkeypatch.setattr(r_script_runner.shutil, 'which', lambda cmd: '/usr/bin/docker' if cmd == 'docker' else None)
    tool_sif = SimpleNamespace(
        env_type='sif',
        runner_type='r_script',
        env_config={'image': str(sif), 'use_docker': True},
        input_schema=None,
        param_schema=None,
    )
    cmd_sif = r_script_runner.build_command(tool_sif, '/tmp/run.R', {}, {}, str(tmp_path))
    assert '--privileged' not in cmd_sif

    tool_docker = SimpleNamespace(
        env_type='docker',
        runner_type='r_script',
        env_config={'image': 'rocker/r-ver:4.3'},
        input_schema=None,
        param_schema=None,
    )
    cmd_docker = r_script_runner.build_command(tool_docker, '/tmp/run.R', {}, {}, str(tmp_path))
    assert 'docker' in cmd_docker[0]
    assert f'{tmp_path.resolve()}:{tmp_path.resolve()}' in cmd_docker


@pytest.mark.anyio
async def test_cancel_task_marks_pending_cancelled(monkeypatch: pytest.MonkeyPatch) -> None:
    task = SimpleNamespace(id=9, user_id=7, status='pending', celery_task_id=None, error_message=None, completed_at=None)
    monkeypatch.setattr(execute, '_get_user_task', AsyncMock(return_value=task))
    db = SimpleNamespace(commit=AsyncMock())
    res = await execute.cancel_task(db, SimpleNamespace(user=SimpleNamespace(id=7)), 9)
    assert task.status == 'cancelled'
    assert res.data == {'id': 9, 'status': 'cancelled'}
    db.commit.assert_awaited_once()


@pytest.mark.anyio
@pytest.mark.parametrize('extension', ['csv', 'txt', 'xlsx', 'xls', 'tsv', 'rds', 'h5ad', 'rda'])
async def test_example_upload_round_trip(tmp_path, monkeypatch, extension):
    from io import BytesIO
    from fastapi import UploadFile
    from backend.app.admin.api.v1.sys import cloud_tool as admin

    monkeypatch.setattr(admin, 'TOOLS_DIR', tmp_path)
    monkeypatch.setattr(cloud_tool, 'TOOLS_DIR', tmp_path)
    filename = f'示例.{extension}'
    saved = await admin.upload_tool_example(UploadFile(BytesIO(b'example'), filename=filename))
    assert saved.data['filename'] == filename
    response = await cloud_tool.download_tool_example(saved.data['url'].split('/tools/data/')[1])
    assert b''.join([chunk async for chunk in response.body_iterator]) == b'example'


@pytest.mark.anyio
async def test_oversize_example_removes_partial_upload(tmp_path, monkeypatch):
    from io import BytesIO
    from fastapi import UploadFile
    from backend.app.admin.api.v1.sys import cloud_tool as admin
    from backend.common.exception.errors import PayloadTooLargeError

    monkeypatch.setattr(admin, 'TOOLS_DIR', tmp_path)
    monkeypatch.setattr(admin.settings, 'UPLOAD_FILE_SIZE_MAX', 3)
    with pytest.raises(PayloadTooLargeError):
        await admin.upload_tool_example(UploadFile(BytesIO(b'1234'), filename='test.csv'))
    assert not list((tmp_path / 'examples').iterdir())


@pytest.mark.anyio
async def test_running_cancel_is_idempotent_without_publishing_terminal_state(monkeypatch):
    task = SimpleNamespace(id=9, status='running', completed_at=None)
    monkeypatch.setattr(execute, '_get_user_task', AsyncMock(return_value=task))
    db = SimpleNamespace(commit=AsyncMock())
    request = SimpleNamespace(user=SimpleNamespace(id=7))
    for _ in range(2):
        result = await execute.cancel_task(db, request, task.id)
        assert result.data['status'] == 'cancelling'
        assert task.completed_at is None
    db.commit.assert_awaited_once()
