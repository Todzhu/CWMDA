import os

from pathlib import Path

import pytest

from backend.app.cloudTools.service.temp_file_service import TemporaryFileManager


def _set_mtime(path: Path, timestamp: float) -> None:
    os.utime(path, (timestamp, timestamp))


def test_cleanup_expired_keeps_fresh_and_active_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = TemporaryFileManager(tmp_path)
    temp_dir = manager.user_temp_dir(7)
    temp_dir.mkdir(parents=True)
    expired = temp_dir / 'expired.rds'
    active = temp_dir / 'active.rds'
    fresh = temp_dir / 'fresh.rds'
    expired.write_bytes(b'expired')
    active.write_bytes(b'active')
    fresh.write_bytes(b'fresh')
    _set_mtime(expired, 100)
    _set_mtime(active, 100)
    _set_mtime(fresh, 950)
    monkeypatch.setattr(
        'backend.app.cloudTools.service.temp_file_service.settings.TEMP_FILE_TTL_SECONDS',
        100,
    )

    stats = manager.cleanup_expired_sync({str(active)}, now=1_000)

    assert not expired.exists()
    assert active.exists()
    assert fresh.exists()
    assert stats['removed_files'] == 1
    assert stats['reclaimed_bytes'] == len(b'expired')
    assert stats['total_files'] == 2


def test_shared_task_input_survives_until_all_tasks_finish(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manager = TemporaryFileManager(tmp_path)
    shared_input = manager.user_temp_dir(7) / 'shared.rds'
    shared_input.parent.mkdir(parents=True)
    shared_input.write_bytes(b'data')
    _set_mtime(shared_input, 100)
    monkeypatch.setattr('backend.app.cloudTools.service.temp_file_service.settings.TEMP_FILE_TTL_SECONDS', 10)

    manager.cleanup_expired_sync({str(shared_input)}, now=1_000)
    assert shared_input.read_bytes() == b'data'

    manager.cleanup_expired_sync(set(), now=1_000)
    assert not shared_input.exists()

def test_cleanup_does_not_follow_symlinked_temp_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = TemporaryFileManager(tmp_path / 'median')
    outside = tmp_path / 'outside'
    outside.mkdir()
    secret = outside / 'secret.rds'
    secret.write_bytes(b'secret')
    user_root = manager.base_dir / '7'
    user_root.mkdir(parents=True)
    (user_root / 'temp').symlink_to(outside, target_is_directory=True)
    monkeypatch.setattr(
        'backend.app.cloudTools.service.temp_file_service.settings.TEMP_FILE_TTL_SECONDS',
        0,
    )

    manager.cleanup_expired_sync(now=1_000)

    assert secret.exists()
