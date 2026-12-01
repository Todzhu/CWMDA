import asyncio

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.app.reporting.api.v1 import reporting


@pytest.mark.parametrize(
    ('initial_status', 'expected_status', 'expected_stage'),
    [
        ('pending', 'cancelled', 'cancelled'),
        ('running', 'cancelling', 'cancelling'),
    ],
)
def test_cancel_report_job_transitions_active_statuses(
    monkeypatch: pytest.MonkeyPatch,
    initial_status: str,
    expected_status: str,
    expected_stage: str,
) -> None:
    config = SimpleNamespace(stage=initial_status, current_sample='sample-1', completed_at=None)
    job = SimpleNamespace(
        id=42,
        user_id=7,
        status=initial_status,
        task_id=None,
        error_message='old error',
        completed_at=None,
        single_cell_qc=config,
    )
    request = SimpleNamespace(user=SimpleNamespace(id=7))
    db = SimpleNamespace(commit=AsyncMock())
    monkeypatch.setattr(reporting.report_job_crud, 'get_by_id', AsyncMock(return_value=job))

    response = asyncio.run(reporting.cancel_report_job(request, db, job.id))

    assert response.data == {'id': job.id, 'status': expected_status}
    assert job.status == expected_status
    assert config.stage == expected_stage
    assert job.error_message is None
    if initial_status == 'pending':
        assert job.completed_at is not None
        assert config.current_sample is None
        assert config.completed_at == job.completed_at
    else:
        assert job.completed_at is None
        assert config.current_sample == 'sample-1'
    db.commit.assert_awaited_once()
