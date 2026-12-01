import os
import signal
import time
from types import SimpleNamespace

import pytest

from backend.app.cloudTools.api.v1 import execute as execute_api
from backend.app.scPipeline.service.execution_state import task_is_lost
from backend.app.scPipeline.service.common import ScPipelineRunnerError
from backend.app.scPipeline.service.io import validate_pipeline_sample_names
from backend.app.scPipeline.service.scanpy_runner import ScanpyPipelineRunner
from backend.common.exception import errors


def _pipeline(*sources):
    return SimpleNamespace(metadata_json={'samples': [{'sample': name, 'path': f'/data/{name}'} for name in sources]})


def _params(*pairs):
    return {'samples': [{'folderName': source, 'sampleName': label, 'enabled': True} for source, label in pairs]}


@pytest.mark.parametrize('label', ['../escaped', '/abs/path', 'a/b', 'a\\b', '.hidden', 'tab\tname', 'x' * 101])
def test_unsafe_sample_labels_are_rejected(label):
    with pytest.raises(ScPipelineRunnerError, match='样本名称'):
        validate_pipeline_sample_names(_pipeline('S1'), _params(('S1', label)))


def test_duplicate_sample_labels_are_rejected():
    with pytest.raises(ScPipelineRunnerError, match='重复'):
        validate_pipeline_sample_names(_pipeline('S1', 'S2'), _params(('S1', 'A1'), ('S2', 'A1')))


def test_label_colliding_with_unrenamed_source_is_rejected():
    params = {'samples': [
        {'folderName': 'S1', 'sampleName': 'S2', 'enabled': True},
        {'folderName': 'S2', 'enabled': True},
    ]}
    with pytest.raises(ScPipelineRunnerError, match='重复'):
        validate_pipeline_sample_names(_pipeline('S1', 'S2'), params)


def test_valid_and_disabled_samples_pass():
    params = _params(('S1', 'Tumor-1'), ('S2', '肿瘤 2'))
    params['samples'].append({'folderName': 'S3', 'sampleName': 'Tumor-1', 'enabled': False})
    validate_pipeline_sample_names(_pipeline('S1', 'S2', 'S3'), params)


def test_step_timeout_stops_the_whole_process_group(tmp_path, monkeypatch):
    pid_file = tmp_path / 'child.pid'
    pipeline = SimpleNamespace(id=1, name='t', species='human', metadata_json={})
    runner = ScanpyPipelineRunner(pipeline, 7, output_root=tmp_path / 'out', timeout_seconds=1)
    command = ['bash', '-c', f'sleep 60 & echo $! > {pid_file}; wait']
    monkeypatch.setattr(ScanpyPipelineRunner, '_worker_command', classmethod(lambda cls, *_: command))
    started = time.monotonic()
    with pytest.raises(ScPipelineRunnerError, match='超过 1 秒'):
        runner.run_step('cluster', {})
    assert time.monotonic() - started < 15
    child = int(pid_file.read_text())
    for _ in range(50):
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            break
        time.sleep(0.1)
    else:
        os.kill(child, signal.SIGKILL)
        pytest.fail('background child survived the step timeout')


class _FakeResult:
    def __init__(self, state, info=None):
        self.state = state
        self.info = info


def _fake_app(result, active):
    calls = []
    inspector = SimpleNamespace(active=lambda: active)
    control = SimpleNamespace(inspect=lambda **kwargs: calls.append(kwargs) or inspector)
    app = SimpleNamespace(AsyncResult=lambda _task_id: result, control=control)
    return app, calls


def test_started_task_missing_from_live_worker_is_lost():
    app, calls = _fake_app(_FakeResult('STARTED', {'hostname': 'celery@w1'}), {'celery@w1': [{'id': 'other'}]})
    assert task_is_lost(app, 'task-1') is True
    assert calls[0]['destination'] == ['celery@w1']


def test_task_still_active_or_worker_unreachable_is_not_lost():
    app, _ = _fake_app(_FakeResult('STARTED', {'hostname': 'celery@w1'}), {'celery@w1': [{'id': 'task-1'}]})
    assert task_is_lost(app, 'task-1') is False
    app, _ = _fake_app(_FakeResult('STARTED', {'hostname': 'celery@w1'}), None)
    assert task_is_lost(app, 'task-1') is False
    app, _ = _fake_app(_FakeResult('PENDING'), {})
    assert task_is_lost(app, 'task-1') is False


def test_finished_task_with_running_step_is_lost():
    app, _ = _fake_app(_FakeResult('FAILURE'), {})
    assert task_is_lost(app, 'task-1') is True


@pytest.mark.anyio
async def test_disabled_tool_cannot_be_executed(monkeypatch):
    async def get(_db, _tool_id):
        return SimpleNamespace(id=3, status=0)

    monkeypatch.setattr(execute_api.cloud_tool_dao, 'get', get)
    request = SimpleNamespace(user=SimpleNamespace(id=7))
    body = SimpleNamespace(files={}, file_urls={}, file_contents={}, params={})
    with pytest.raises(errors.ForbiddenError):
        await execute_api.execute_tool(None, request, 3, body)
