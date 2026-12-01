import asyncio
import threading
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.app.projectInfo.service.lims_project_service import LimsProjectService, LimsProjectServiceError


@pytest.mark.anyio
async def test_lims_cached_reads_do_not_rerun_ddl_and_accept_hyphen_project_no(monkeypatch):
    LimsProjectService._cache_tables_ensured.clear()
    service = LimsProjectService()
    ensure_mock = AsyncMock(side_effect=lambda _db: LimsProjectService._cache_tables_ensured.add((service.cache_table_name, service.sync_log_table_name)))
    monkeypatch.setattr(service, 'ensure_cache_tables', ensure_mock)

    db = SimpleNamespace(
        execute=AsyncMock(return_value=SimpleNamespace(mappings=lambda: SimpleNamespace(all=lambda: []))),
        commit=AsyncMock(),
    )
    res1 = await service.resolve_cached_main_project(db, 'DZQD-2025-SC01-01')
    res2 = await service.resolve_cached_main_project(db, 'DZQD-2025-SC01-02')
    assert res1['main_project_no'] == 'DZQD-2025-SC01'
    assert res2['matched_count'] == 0
    ensure_mock.assert_awaited_once()


def test_lims_error_details_are_sanitized(monkeypatch):
    service = LimsProjectService()
    monkeypatch.setenv('LIMS_DB_PASSWORD', 'secret')
    monkeypatch.setattr('pymysql.connect', lambda **_kwargs: (_ for _ in ()).throw(RuntimeError('secret host 10.0.0.9 password=secret')))
    with pytest.raises(LimsProjectServiceError) as exc_info:
        service._connect()
    assert '10.0.0.9' not in str(exc_info.value)
    assert 'secret' not in str(exc_info.value)


@pytest.mark.anyio
async def test_lims_remote_query_does_not_block_event_loop(monkeypatch):
    service = LimsProjectService()
    entered, release = threading.Event(), threading.Event()
    def fetch():
        entered.set()
        assert release.wait(2)
        return []
    monkeypatch.setattr(service, '_fetch_remote_projects', fetch)
    monkeypatch.setattr(service, 'ensure_cache_tables', AsyncMock())
    monkeypatch.setattr(service, '_create_sync_log', AsyncMock(return_value=1))
    finish = AsyncMock()
    monkeypatch.setattr(service, '_finish_sync_log', finish)
    db = SimpleNamespace(execute=AsyncMock(), commit=AsyncMock(), rollback=AsyncMock())
    pending = asyncio.create_task(service.sync_to_cache(db))
    try:
        assert await asyncio.wait_for(asyncio.to_thread(entered.wait, 1), 1.5)
        assert not pending.done()
    finally:
        release.set()
    assert await pending == {'total': 0, 'synced': 0, 'status': 'success'}
    db.commit.assert_awaited_once()
    finish.assert_awaited_once()
