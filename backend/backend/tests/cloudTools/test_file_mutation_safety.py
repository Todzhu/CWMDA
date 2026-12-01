import importlib
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.app.cloudTools.service.user_file_service import UserFileService

module = importlib.import_module('backend.app.cloudTools.service.user_file_service')


@pytest.mark.anyio
async def test_archive_collision_does_not_delete_another_upload(tmp_path, monkeypatch):
    monkeypatch.setattr(module, 'MEDIAN_DIR', tmp_path)
    service = UserFileService()
    monkeypatch.setattr(service, '_resolve_name_conflict', AsyncMock(return_value='sample'))
    monkeypatch.setattr(service, '_build_storage_path', AsyncMock(return_value='sample'))
    directory = tmp_path / '7' / 'sample'
    directory.mkdir(parents=True)
    result = directory / 'data.csv'
    result.write_text('keep')
    upload = directory.parent / '.sample.uploading.zip'
    upload.write_bytes(b'first upload')
    with pytest.raises(ValueError, match='正在上传'):
        await service._upload_archive_file(None, 7, None, None, 'sample.zip', quota_remaining=100)
    assert result.read_text() == 'keep'
    assert upload.read_bytes() == b'first upload'


@pytest.mark.anyio
async def test_file_collision_does_not_truncate_or_remove_existing_file(tmp_path):
    target = tmp_path / 'counts.csv'
    target.write_bytes(b'keep')
    with pytest.raises(FileExistsError):
        await UserFileService._write_upload_file(SimpleNamespace(read=AsyncMock(return_value=b'new')), target, 10)
    assert target.read_bytes() == b'keep'


@pytest.mark.anyio
async def test_batch_validates_every_id_before_touching_files(tmp_path, monkeypatch):
    monkeypatch.setattr(module, 'MEDIAN_DIR', tmp_path)
    path = tmp_path / '7' / 'counts.csv'
    path.parent.mkdir()
    path.write_text('keep')
    record = SimpleNamespace(user_id=7, storage_path='counts.csv')
    dao = SimpleNamespace(get_by_id=AsyncMock(side_effect=[record, None]), delete=AsyncMock())
    monkeypatch.setattr(module, 'user_file_dao', dao)
    with pytest.raises(ValueError, match='文件不存在'):
        await UserFileService().batch_delete(None, 7, [1, 999])
    assert path.read_text() == 'keep'
    dao.delete.assert_not_awaited()


@pytest.mark.anyio
@pytest.mark.parametrize('fail_commit', [True, False])
async def test_batch_restores_on_commit_failure_and_handles_parent_child_selection(tmp_path, monkeypatch, fail_commit):
    monkeypatch.setattr(module, 'MEDIAN_DIR', tmp_path)
    path = tmp_path / '7' / 'folder' / 'counts.csv'
    path.parent.mkdir(parents=True)
    path.write_text('keep')
    records = [SimpleNamespace(user_id=7, storage_path=value) for value in ('folder', 'folder/counts.csv')]
    dao = SimpleNamespace(get_by_id=AsyncMock(side_effect=records), delete=AsyncMock())
    monkeypatch.setattr(module, 'user_file_dao', dao)
    db = SimpleNamespace(commit=AsyncMock(), rollback=AsyncMock())
    if fail_commit:
        db.commit.side_effect = RuntimeError('commit failed')
        with pytest.raises(RuntimeError, match='commit failed'):
            await UserFileService().batch_delete(db, 7, [2, 1, 1])
        assert path.read_text() == 'keep'
        db.rollback.assert_awaited_once()
    else:
        await UserFileService().batch_delete(db, 7, [2, 1, 1])
        assert not path.parent.exists()
        assert not list((tmp_path / '7' / '.trash').iterdir())
    assert dao.delete.await_count == 2


@pytest.mark.anyio
async def test_upload_collision_preserves_file_through_service_error_handler(tmp_path, monkeypatch):
    monkeypatch.setattr(module, 'MEDIAN_DIR', tmp_path)
    dao = SimpleNamespace(lock_storage_usage=AsyncMock(return_value=0), check_name_exists=AsyncMock(return_value=False))
    monkeypatch.setattr(module, 'user_file_dao', dao)
    target = tmp_path / '7' / 'counts.csv'
    target.parent.mkdir()
    target.write_bytes(b'keep')
    with pytest.raises(ValueError, match='正在上传'):
        await UserFileService().upload_file(None, 7, SimpleNamespace(filename='counts.csv', size=3))
    assert target.read_bytes() == b'keep'
