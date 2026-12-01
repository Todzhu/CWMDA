import importlib
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.cloudTools.model.user_file import UserFile
from backend.app.cloudTools.service.user_file_service import UserFileService

module = importlib.import_module('backend.app.cloudTools.service.user_file_service')


class AsyncAdapter:
    def __init__(self, session):
        self.session = session

    async def execute(self, statement):
        return self.session.execute(statement)

    async def refresh(self, instance):
        self.session.refresh(instance)


@pytest.mark.parametrize('name', ['.', '..', 'a/b', 'a\\b', '/tasks'])
def test_folder_names_cannot_alias_paths(name):
    with pytest.raises(ValueError):
        UserFileService._validate_name(name)


@pytest.mark.anyio
@pytest.mark.parametrize('name', ['tasks', 'temp', 'sc-pipeline', 'reporting'])
async def test_reserved_directories_cannot_be_created(tmp_path, monkeypatch, name):
    monkeypatch.setattr(module, 'MEDIAN_DIR', tmp_path)
    monkeypatch.setattr(module.user_file_dao, 'check_name_exists', AsyncMock(return_value=False))
    with pytest.raises(ValueError, match='系统存储目录'):
        await UserFileService().create_folder(None, 7, name)
    assert not (tmp_path / '7' / name).exists()


@pytest.mark.anyio
@pytest.mark.parametrize('storage_path', ['.', 'tasks', 'tasks/job', 'temp/file', 'sc-pipeline/1', '../8/data'])
async def test_delete_rejects_legacy_records_pointing_to_protected_paths(tmp_path, monkeypatch, storage_path):
    monkeypatch.setattr(module, 'MEDIAN_DIR', tmp_path)
    marker = tmp_path / '7' / 'tasks' / 'result.txt'
    marker.parent.mkdir(parents=True)
    marker.write_text('keep')
    record = SimpleNamespace(user_id=7, type='folder', storage_path=storage_path)
    monkeypatch.setattr(module.user_file_dao, 'get_by_id', AsyncMock(return_value=record))
    with pytest.raises(ValueError):
        await UserFileService().delete(None, 7, 1)
    assert marker.read_text() == 'keep'


def test_cloud_paths_reject_symlinks_into_internal_directories(tmp_path, monkeypatch):
    monkeypatch.setattr(module, 'MEDIAN_DIR', tmp_path)
    root = tmp_path / '7'
    (root / 'tasks').mkdir(parents=True)
    (root / 'alias').symlink_to(root / 'tasks', target_is_directory=True)
    with pytest.raises(ValueError):
        UserFileService()._resolve_cloud_path(7, 'alias')


@pytest.mark.anyio
async def test_rename_and_move_keep_every_descendant_path_valid(tmp_path, monkeypatch):
    monkeypatch.setattr(module, 'MEDIAN_DIR', tmp_path)
    engine = create_engine('sqlite:///:memory:')
    UserFile.__table__.create(engine)
    with Session(engine) as session:
        records = [
            UserFile(user_id=7, name='old', type='folder', storage_path='old'),
            UserFile(user_id=7, name='nested', type='folder', parent_id=1, storage_path='old/nested'),
            UserFile(user_id=7, name='data.csv', type='file', parent_id=2, storage_path='old/nested/data.csv'),
            UserFile(user_id=7, name='dest', type='folder', storage_path='dest'),
        ]
        for index, record in enumerate(records, 1):
            record.id = index
        session.add_all(records)
        session.commit()
        root = tmp_path / '7'
        (root / 'old/nested').mkdir(parents=True)
        (root / 'old/nested/data.csv').write_text('gene,cell')
        (root / 'dest').mkdir()
        service, db = UserFileService(), AsyncAdapter(session)

        await service.rename(db, 7, 1, 'renamed')
        assert [record.storage_path for record in records[:3]] == [
            'renamed', 'renamed/nested', 'renamed/nested/data.csv',
        ]
        await service.move(db, 7, 1, 4)
        assert [record.storage_path for record in records[:3]] == [
            'dest/renamed', 'dest/renamed/nested', 'dest/renamed/nested/data.csv',
        ]
        assert (root / records[2].storage_path).read_text() == 'gene,cell'
    engine.dispose()
