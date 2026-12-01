from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from backend.app.scPipeline.api.v1 import sc_pipeline as api
from backend.app.scPipeline.service import output_manifest


@pytest.mark.anyio
async def test_cancel_pipeline_step_revokes_task_and_updates_status(monkeypatch: pytest.MonkeyPatch) -> None:
    step0 = SimpleNamespace(step_index=0, step_type='data_load', status='completed', task_id='t0', error_message=None, completed_at=datetime.now(), execution_context=None)
    step1 = SimpleNamespace(step_index=1, step_type='qc', status='running', task_id='celery-123', error_message=None, completed_at=None, execution_context={'k': 1})
    pipeline = SimpleNamespace(id=11, user_id=7, status='running', steps=[step0, step1], updated_at=datetime.now())

    async def get_by_id(_db, _pid, for_update=False):
        assert for_update is True
        return pipeline

    monkeypatch.setattr(api.sc_pipeline_crud, 'get_by_id', get_by_id)
    revoked: list[tuple[str, bool, str]] = []
    monkeypatch.setattr(
        api.run_sc_pipeline_step.app.control,
        'revoke',
        lambda tid, terminate=False, signal='SIGTERM': revoked.append((tid, terminate, signal)),
    )
    db = SimpleNamespace(commit=AsyncMock())
    request = SimpleNamespace(user=SimpleNamespace(id=7))

    resp = await api.cancel_pipeline_step(request=request, db=db, pipeline_id=11, step_index=1)
    assert resp.data == {'step_index': 1, 'status': 'error'}
    assert step1.status == 'error'
    assert step1.error_message == '任务已由用户取消'
    assert step1.execution_context is None
    assert pipeline.status == 'error'
    assert revoked == [('celery-123', True, 'SIGTERM')]
    db.commit.assert_awaited_once()

    with pytest.raises(HTTPException) as exc_info:
        await api.cancel_pipeline_step(request=request, db=db, pipeline_id=11, step_index=0)
    assert exc_info.value.status_code == 409


@pytest.mark.anyio
async def test_save_pipeline_files_to_mydata_validates_and_delegates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(output_manifest, 'pipeline_output_root', lambda *_: tmp_path)
    monkeypatch.setattr(api, 'pipeline_output_root', lambda *_: tmp_path)

    step0 = SimpleNamespace(step_index=0, step_type='data_load', status='completed')
    pipeline = SimpleNamespace(id=22, user_id=7, name='PBMC项目', status='completed', metadata_json={}, steps=[step0])

    async def get_by_id(_db, _pid):
        return pipeline

    monkeypatch.setattr(api.sc_pipeline_crud, 'get_by_id', get_by_id)

    qc_dir = tmp_path / '02-QC'
    qc_dir.mkdir(parents=True)
    violin = qc_dir / 'violin.png'
    violin.write_bytes(b'pngdata')
    hidden = tmp_path / '.downloads'
    hidden.mkdir()
    (hidden / 'cache.zip').write_bytes(b'zip')

    captured: dict = {}

    async def fake_save(db, user_id, source_files, folder_name, parent_id):
        captured['user_id'] = user_id
        captured['source_files'] = source_files
        captured['folder_name'] = folder_name
        captured['parent_id'] = parent_id
        return {'folder_id': 9, 'folder_name': folder_name, 'saved_count': len(source_files), 'total_size': 7}

    monkeypatch.setattr(api.user_file_service, 'save_directory_files_to_mydata', fake_save)

    request = SimpleNamespace(user=SimpleNamespace(id=7))
    resp = await api.save_pipeline_files_to_mydata(
        request=request,
        db=SimpleNamespace(),
        pipeline_id=22,
        body=api.SavePipelineToMyDataRequest(file_paths=['02-QC/violin.png'], parent_id=5),
    )
    assert resp.data['saved_count'] == 1
    assert captured['folder_name'] == 'PBMC项目'
    assert captured['parent_id'] == 5
    assert captured['source_files'] == [('02-QC/violin.png', violin.resolve(), 7)]

    with pytest.raises(HTTPException) as bad_exc:
        await api.save_pipeline_files_to_mydata(
            request=request,
            db=SimpleNamespace(),
            pipeline_id=22,
            body=api.SavePipelineToMyDataRequest(file_paths=['missing.png']),
        )
    assert bad_exc.value.status_code == 400


def test_bulk_save_reads_manifest_once_and_checks_resolved_paths(tmp_path, monkeypatch):
    import json

    root = tmp_path / 'pipeline' / '.runs' / 'version'
    root.mkdir(parents=True)
    names = ['a.txt', 'b.txt', 'c.txt']
    for name in names:
        (root / name).write_text(name)
    manifest = root / output_manifest.MANIFEST_NAME
    manifest.write_text(json.dumps({'files': names}))
    read_text = Path.read_text
    reads = []

    def tracked_read(path, *args, **kwargs):
        if path == manifest:
            reads.append(path)
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'read_text', tracked_read)
    assert [name for name, _, _ in api._select_pipeline_files(root, 1, None)] == names
    assert reads == [manifest]
    outside = tmp_path / 'outside.txt'
    outside.write_text('outside')
    (root / names[0]).unlink()
    (root / names[0]).symlink_to(outside)
    with pytest.raises(HTTPException):
        api._select_pipeline_files(root, 1, [names[0]])
