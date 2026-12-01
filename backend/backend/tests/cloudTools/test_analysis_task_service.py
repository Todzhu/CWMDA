from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

import pytest

from backend.app.cloudTools.model import AnalysisTask
from backend.app.cloudTools.service import analysis_task_service as service_module
from backend.app.cloudTools.service.analysis_task_service import (
    AnalysisTaskService,
    claim_pending_analysis_task,
    finish_running_analysis_task,
)
from backend.common.exception import errors


def _request_data(**overrides: Any) -> SimpleNamespace:
    values = {
        'files': {'input': 12},
        'file_contents': {'metadata': 'sample,group\na,A'},
        'file_urls': {},
        'params': {'resolution': 0.5},
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_submission_fingerprint_is_stable_and_content_sensitive() -> None:
    first = AnalysisTaskService.build_fingerprint(tool_id=3, request_data=_request_data())
    reordered = AnalysisTaskService.build_fingerprint(
        tool_id=3,
        request_data=_request_data(
            files={'input': 12},
            params={'resolution': 0.5},
        ),
    )
    changed = AnalysisTaskService.build_fingerprint(
        tool_id=3,
        request_data=_request_data(file_contents={'metadata': 'sample,group\nb,B'}),
    )

    assert first == reordered
    assert first != changed


def test_duplicate_submission_is_rejected_before_concurrency_limits() -> None:
    with pytest.raises(errors.ConflictError, match='重复提交'):
        AnalysisTaskService._validate_limits(global_count=999, user_count=999, duplicate=True)


def test_user_and_global_concurrency_limits_return_429(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service_module.settings, 'ANALYSIS_TASK_MAX_ACTIVE_PER_USER', 2)
    monkeypatch.setattr(service_module.settings, 'ANALYSIS_TASK_MAX_ACTIVE_GLOBAL', 4)

    with pytest.raises(errors.RequestError) as user_error:
        AnalysisTaskService._validate_limits(global_count=2, user_count=2, duplicate=False)
    assert user_error.value.code == 429

    with pytest.raises(errors.RequestError) as global_error:
        AnalysisTaskService._validate_limits(global_count=4, user_count=1, duplicate=False)
    assert global_error.value.code == 429


def test_stale_reason_detects_pending_and_running_timeouts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service_module.settings, 'ANALYSIS_TASK_PENDING_TIMEOUT_SECONDS', 60)
    monkeypatch.setattr(service_module.settings, 'ANALYSIS_TASK_RUNNING_TIMEOUT_SECONDS', 120)
    now = datetime(2026, 8, 28, 12, 0, 0, tzinfo=timezone.utc)
    pending = SimpleNamespace(status='pending', created_at=now - timedelta(seconds=61), started_at=None)
    running = SimpleNamespace(
        status='running',
        created_at=now - timedelta(hours=1),
        started_at=now - timedelta(seconds=121),
    )
    fresh = SimpleNamespace(status='pending', created_at=now - timedelta(seconds=30), started_at=None)

    assert '排队超时' in AnalysisTaskService.stale_reason(pending, now=now)
    assert '运行超时' in AnalysisTaskService.stale_reason(running, now=now)
    assert AnalysisTaskService.stale_reason(fresh, now=now) is None


def test_claim_pending_task_is_atomic() -> None:
    class Result:
        rowcount = 1

    class FakeDb:
        committed = False
        statement = None

        def execute(self, statement: Any) -> Result:
            self.statement = statement
            return Result()

        def commit(self) -> None:
            self.committed = True

    db = FakeDb()

    assert claim_pending_analysis_task(db, 42) is True
    assert db.committed is True
    compiled = str(db.statement.compile(compile_kwargs={'literal_binds': True}))
    assert "status = 'pending'" in compiled
    assert 'analysis_task.id = 42' in compiled


def test_finish_task_only_transitions_running_state() -> None:
    class Result:
        rowcount = 1

    class FakeDb:
        committed = False
        statement = None

        def execute(self, statement: Any) -> Result:
            self.statement = statement
            return Result()

        def commit(self) -> None:
            self.committed = True

    db = FakeDb()

    assert finish_running_analysis_task(db, 42, status='completed') is True
    compiled = str(db.statement.compile(compile_kwargs={'literal_binds': True}))
    assert "status = 'running'" in compiled
    assert "status='completed'" in compiled.replace(' ', '')


@pytest.mark.anyio
async def test_submission_lock_is_released_when_validation_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import AsyncMock, MagicMock
    db = MagicMock()
    db.commit = AsyncMock()
    db.execute = AsyncMock(return_value=MagicMock())
    transaction = db.begin.return_value

    async def reject(*_args: Any, **_kwargs: Any) -> None:  # noqa: RUF029
        raise errors.ConflictError(msg='duplicate')

    monkeypatch.setattr(AnalysisTaskService, '_validate_submission', reject)
    task = AnalysisTask(user_id=7, tool_id=3)

    with pytest.raises(errors.ConflictError):
        await AnalysisTaskService().create_guarded(db, task, fingerprint='f' * 64)

    transaction.__aexit__.assert_awaited_once()
    assert transaction.__aexit__.await_args.args[0] is errors.ConflictError
