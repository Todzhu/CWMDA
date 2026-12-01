import importlib
import os
import subprocess
import sys

from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette_context.middleware import ContextMiddleware

from backend.app.reporting.service import job_control, process_control as legacy_process_control, reporting_service
from backend.app.scPipeline.service import output_manifest
from backend.app.task.celery import celery_app
from backend.app.task.tasks import (
    r_script_runner,
    reporting as reporting_tasks,
    sc_pipeline_recovery,
    sc_pipeline_runner,
    single_cell_qc as sc_qc_tasks,
)
from backend.app.task.tasks.project_info import tasks as project_info_tasks
from backend.common.cache import decorator as cache_decorator
from backend.common.execution import locks as exec_locks, process_control as common_process_control
from backend.common.model import MappedBase
from backend.common.observability.prometheus import PROMETHEUS_APP_NAME, PROMETHEUS_REQUEST_IN_PROGRESS_GAUGE
from backend.common.storage import get_median_dir, get_report_templates_root, get_tools_dir
from backend.core.conf import settings
from backend.database.sync_db import sync_db_session
from backend.middleware.access_middleware import AccessMiddleware, get_metric_path


def test_cloud_tools_use_configured_median_dir_on_startup(tmp_path: Path) -> None:
    check_roots = """
from pathlib import Path
from sys import argv
from backend.app.cloudTools.api.v1 import cloud_tool, execute
from backend.app.cloudTools.service.temp_file_service import temp_file_manager
from backend.app.cloudTools.service.user_file_service import user_file_service

root = Path(argv[1])
assert cloud_tool.MEDIAN_DIR == execute.MEDIAN_DIR == root
assert user_file_service._get_user_root(7) == root / '7'
assert temp_file_manager.user_temp_dir(7) == root / '7/temp'
"""
    subprocess.run(
        [sys.executable, '-c', check_roots, str(tmp_path)],
        cwd=Path(__file__).resolve().parents[2],
        env={**os.environ, 'MEDIAN_DIR': str(tmp_path)},
        check=True,
    )


def test_all_worker_modules_share_canonical_sync_db_and_process_control() -> None:
    for mod in (
        r_script_runner,
        reporting_tasks,
        sc_qc_tasks,
        sc_pipeline_runner,
        sc_pipeline_recovery,
        project_info_tasks,
        job_control,
    ):
        assert mod.sync_db_session is sync_db_session

    assert legacy_process_control.run_cancellable_process is common_process_control.run_cancellable_process
    assert legacy_process_control.terminate_process_group is common_process_control.terminate_process_group
    assert output_manifest.execution_lock is exec_locks.execution_lock


def test_common_process_control_runs_standalone_without_pythonpath(tmp_path: Path) -> None:
    process = subprocess.Popen(
        [
            sys.executable,
            common_process_control.__file__,
            str(tmp_path),
            '0',
            '0',
            sys.executable,
            '-c',
            'print("OK")',
        ],
        cwd=str(tmp_path),
        env={'PATH': '/usr/bin:/bin'},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        returncode = process.wait(timeout=10)
        stdout = process.stdout.read() if process.stdout else ''
    finally:
        if process.stdin:
            process.stdin.close()
        process.wait(timeout=5)
    assert returncode == 0
    assert stdout.strip() == 'OK'


def test_legacy_process_control_shim_runs_standalone_without_pythonpath(tmp_path: Path) -> None:
    process = subprocess.Popen(
        [
            sys.executable,
            legacy_process_control.__file__,
            str(tmp_path),
            '0',
            '0',
            sys.executable,
            '-c',
            'print("SHIM_OK")',
        ],
        cwd=str(tmp_path),
        env={'PATH': '/usr/bin:/bin'},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        returncode = process.wait(timeout=10)
        stdout = process.stdout.read() if process.stdout else ''
    finally:
        if process.stdin:
            process.stdin.close()
        process.wait(timeout=5)
    assert returncode == 0
    assert stdout.strip() == 'SHIM_OK'


def test_scanpy_runner_runs_without_redis_sqlalchemy_or_pydantic_settings(tmp_path: Path) -> None:
    runner_script = Path(__file__).resolve().parents[1] / 'app' / 'scPipeline' / 'service' / 'scanpy_runner.py'
    probe = f"""
import runpy, sys
from pathlib import Path
from types import SimpleNamespace

class _BlockWebDeps:
    BLOCKED = ('redis', 'sqlalchemy', 'pydantic_settings')
    def find_spec(self, fullname, path, target=None):
        top = fullname.split('.')[0]
        if top in self.BLOCKED:
            raise ModuleNotFoundError(f"No module named '{{top}}'")
        return None

sys.meta_path.insert(0, _BlockWebDeps())
ns = runpy.run_path({str(runner_script)!r}, run_name='not_main')
Runner = ns['ScanpyPipelineRunner']
p = SimpleNamespace(id=1, name='demo', species='human', metadata_json={{}})
r1 = Runner(p, 7, output_root=Path({str(tmp_path)!r}))
r2 = Runner(p, 7)
env = r1._r_render_env()
assert isinstance(env, dict)
from backend.common.execution.locks import execution_lock
with execution_lock(Path({str(tmp_path)!r})):
    pass
print('ISOLATED_OK')
"""
    completed = subprocess.run(
        [sys.executable, '-c', probe],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert completed.returncode == 0, f'stdout={completed.stdout}\nstderr={completed.stderr}'
    assert 'ISOLATED_OK' in completed.stdout


@pytest.mark.anyio
async def test_redis_lock_releases_only_owned_token(monkeypatch: pytest.MonkeyPatch) -> None:
    state: dict[str, str] = {}

    class FakeRedis:
        async def set(self, key: str, value: str, *, nx: bool = False, ex: int | None = None) -> bool:
            if nx and key in state:
                return False
            state[key] = value
            return True

        async def eval(self, _script: str, _numkeys: int, key: str, token: str) -> int:
            if state.get(key) == token:
                state.pop(key, None)
                return 1
            return 0

    monkeypatch.setattr('backend.database.redis.redis_client', FakeRedis())

    async with exec_locks.redis_lock('test:lock', ttl_seconds=30) as acquired:
        assert acquired is True
        assert 'test:lock' in state
        async with exec_locks.redis_lock('test:lock', ttl_seconds=30) as second:
            assert second is False
        # Simulate expiry + takeover by another worker before first exits
        state['test:lock'] = 'other-owner'

    # First holder must NOT delete other-owner's lock
    assert state['test:lock'] == 'other-owner'


def test_storage_helpers_respect_configured_overrides(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    custom_median = tmp_path / 'ext_median'
    custom_tools = tmp_path / 'ext_tools'
    custom_reports = tmp_path / 'ext_reports'
    monkeypatch.setattr(settings, 'MEDIAN_DIR', str(custom_median))
    monkeypatch.setattr(settings, 'TOOLS_DIR', str(custom_tools))
    monkeypatch.setattr(settings, 'REPORT_TEMPLATES_ROOT', str(custom_reports))

    assert get_median_dir() == custom_median
    assert get_tools_dir() == custom_tools
    assert get_report_templates_root() == custom_reports
    assert reporting_service.build_output_dir(7, 99) == custom_median / '7' / 'reporting' / '99'
    assert reporting_service.build_mock_report_root() == custom_reports


@pytest.mark.anyio
async def test_cache_invalidate_single_key_passes_is_delete_prefix_false(monkeypatch: pytest.MonkeyPatch) -> None:
    publish_mock = AsyncMock()
    monkeypatch.setattr(cache_decorator.settings, 'CACHE_LOCAL_ENABLED', True)
    monkeypatch.setattr(cache_decorator.local_cache_manager, 'delete', lambda _k: None)
    monkeypatch.setattr(cache_decorator.cache_pubsub_manager, 'publish_invalidation', publish_mock)
    monkeypatch.setattr(cache_decorator.redis_client, 'delete', AsyncMock())

    @cache_decorator.cache_invalidate('test:cache', key='item_id')
    async def update_item(item_id: int) -> str:
        return f'ok-{item_id}'

    result = await update_item(item_id=42)
    assert result == 'ok-42'
    publish_mock.assert_awaited_once_with('test:cache:42', is_delete_prefix=False)


def test_access_middleware_does_not_leak_in_progress_gauge_on_errors() -> None:
    app = FastAPI()
    app.add_middleware(AccessMiddleware)
    app.add_middleware(ContextMiddleware)

    @app.get('/api/v1/items/{item_id}')
    async def get_item(item_id: int) -> dict:
        return {'id': item_id}

    @app.get('/api/v1/boom')
    async def boom() -> None:
        raise RuntimeError('boom')

    gauge = PROMETHEUS_REQUEST_IN_PROGRESS_GAUGE.labels(
        app_name=PROMETHEUS_APP_NAME,
        method='GET',
        path=settings.FASTAPI_API_V1_PATH,
    )
    before = gauge._value.get()

    client = TestClient(app, raise_server_exceptions=False)
    assert client.get('/api/v1/items/123').status_code == 200
    assert client.get('/api/v1/boom').status_code == 500
    assert client.get('/api/v1/missing/999').status_code == 404

    after = gauge._value.get()
    assert after == before


def test_celery_isolates_heavy_analysis_and_mock_report_from_default_queue() -> None:
    routes = celery_app.conf.task_routes
    assert routes['run_r_script'] == {'queue': settings.ANALYSIS_CELERY_QUEUE}
    assert routes['run_mock_report'] == {'queue': settings.ANALYSIS_CELERY_QUEUE}
    assert routes['run_sc_pipeline_step'] == {'queue': settings.SC_PIPELINE_QUEUE}
    assert routes['run_single_cell_qc_report'] == {'queue': settings.SC_QC_CELERY_QUEUE}
    assert settings.SC_QC_CELERY_QUEUE == 'single_cell_qc'


def test_alembic_model_modules_populate_metadata() -> None:
    for mod in (
        'backend.app.admin.model',
        'backend.app.cloudTools.model',
        'backend.app.projectInfo.model',
        'backend.app.reporting.model',
        'backend.app.scPipeline.model',
        'backend.app.task.model',
    ):
        importlib.import_module(mod)

    tables = set(MappedBase.metadata.tables.keys())
    for expected in (
        'sys_user',
        'cloud_tool',
        'analysis_task',
        'sys_user_file',
        'sc_pipeline',
        'sc_pipeline_step',
        'report_job',
        'single_cell_qc_report',
        'project_lims_info_cache',
    ):
        assert expected in tables
