import os
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from backend.app.scPipeline.service import download_cache
from backend.app.scPipeline.service.download_cache import (
    DOWNLOAD_CACHE_TTL_SECONDS,
    STALE_RUN_TTL_SECONDS,
    expired_downloads,
)


def test_expired_downloads_include_legacy_and_stale_current_but_keep_fresh_and_symlinks(tmp_path):
    cache = tmp_path / '.downloads'
    cache.mkdir()
    now = DOWNLOAD_CACHE_TTL_SECONDS * 3
    old = cache / 'sc_pipeline_results_old.zip'
    legacy = cache / 'sc_pipeline_results.zip'
    stale_current = cache / 'sc_pipeline_results_current.zip'
    fresh = cache / 'sc_pipeline_results_recent.zip'
    for idx, path in enumerate((old, legacy, stale_current)):
        path.write_bytes(b'zip')
        os.utime(path, (idx + 1, idx + 1))
    fresh.write_bytes(b'zip')
    os.utime(fresh, (now - 60, now - 60))

    history = tmp_path / '.history/old/results.rds'
    history.parent.mkdir(parents=True)
    history.write_bytes(b'keep')
    alias = cache / 'sc_pipeline_results_alias.zip'
    alias.symlink_to(history)

    candidates = expired_downloads(tmp_path, current_task_id='current', now=now)
    assert candidates == [old, legacy, stale_current]
    assert history.read_bytes() == b'keep'


def test_recent_download_is_protected_for_the_transfer(tmp_path):
    cache = tmp_path / '.downloads'
    cache.mkdir()
    for index in range(2):
        path = cache / f'sc_pipeline_results_{index}.zip'
        path.write_bytes(b'zip')
        os.utime(path, (100 + index, 100 + index))
    assert expired_downloads(tmp_path, current_task_id=None, now=200) == []


def test_archives_in_old_run_views_expire_without_deleting_analysis(tmp_path):
    for version in ('old', 'current', 'recent'):
        view = tmp_path / '.runs' / version
        (view / '.downloads').mkdir(parents=True)
        archive = view / '.downloads/sc_pipeline_results_same-report-task.zip'
        archive.write_bytes(b'zip')
        os.utime(archive, (100, 100))
        (view / 'result.rds').write_bytes(b'keep')
    now = DOWNLOAD_CACHE_TTL_SECONDS * 3
    recent = tmp_path / '.runs/recent/.downloads/sc_pipeline_results_same-report-task.zip'
    os.utime(recent, (now, now))
    current = tmp_path / '.runs/current/.downloads/sc_pipeline_results_same-report-task.zip'
    os.utime(current, (now - 10, now - 10))
    candidates = expired_downloads(tmp_path, current_task_id='same-report-task', current_version='current', now=now)
    assert candidates == [tmp_path / '.runs/old/.downloads/sc_pipeline_results_same-report-task.zip']
    assert all(path.read_bytes() == b'keep' for path in (tmp_path / '.runs').glob('*/result.rds'))


@pytest.mark.anyio
async def test_cleanup_prunes_expired_archives_and_stale_unreferenced_runs(tmp_path, monkeypatch):
    pipeline = SimpleNamespace(id=1, user_id=7, status='completed', steps=[], metadata_json={'output_version': 'current'})
    session = MagicMock()
    session.execute = AsyncMock()
    session.execute.return_value = MagicMock()
    session.execute.return_value.scalars.return_value.all.return_value = [pipeline.id]
    session.commit = AsyncMock()
    session_context = MagicMock()
    session_context.__aenter__.return_value = session
    monkeypatch.setattr(download_cache, 'async_db_session', lambda: session_context)
    monkeypatch.setattr(download_cache.sc_pipeline_crud, 'get_by_id', AsyncMock(return_value=pipeline))
    monkeypatch.setattr(download_cache.settings, 'MEDIAN_DIR', str(tmp_path))

    runs = tmp_path / '7/sc-pipeline/1/.runs'
    old = runs / 'old'
    current = runs / 'current'
    stale_orphan = runs / 'stale_orphan'
    fresh_orphan = runs / 'fresh_orphan'
    for run in (old, current, stale_orphan, fresh_orphan):
        (run / '.downloads').mkdir(parents=True)
    (current / 'cycle').symlink_to('cycle')
    upstream = old / '01-CellRanger'
    upstream.mkdir()
    (upstream / 'counts.csv').write_bytes(b'counts')
    (current / '01-CellRanger').symlink_to(upstream, target_is_directory=True)

    old_zip = old / '.downloads/sc_pipeline_results_old.zip'
    old_zip.write_bytes(b'old zip')
    os.utime(old_zip, (1, 1))
    current_zip = current / '.downloads/sc_pipeline_results_current.zip'
    current_zip.write_bytes(b'current zip')

    stale_mtime = time.time() - STALE_RUN_TTL_SECONDS - 60
    os.utime(stale_orphan, (stale_mtime, stale_mtime))

    preview = await download_cache.cleanup_expired_downloads(dry_run=True, keep_recent_runs=0)
    assert {item['path'] for item in preview} == {str(old_zip), str(stale_orphan)}
    assert old_zip.is_file()
    assert stale_orphan.is_dir()

    result = await download_cache.cleanup_expired_downloads(dry_run=False, keep_recent_runs=0)
    assert {item['path'] for item in result} == {str(old_zip), str(stale_orphan)}
    assert not old_zip.exists()
    assert not stale_orphan.exists()
    assert fresh_orphan.is_dir()
    assert current_zip.is_file()
    assert (current / '01-CellRanger/counts.csv').read_bytes() == b'counts'
