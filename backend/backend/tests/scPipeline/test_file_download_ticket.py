import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.responses import FileResponse

from backend.app.scPipeline.api.v1 import sc_pipeline as api
from backend.app.scPipeline.service import output_manifest


@pytest.fixture
def ticket_setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    pipeline = SimpleNamespace(id=130, user_id=7, metadata_json={})
    monkeypatch.setattr(output_manifest, 'pipeline_output_root', lambda *_: tmp_path)
    monkeypatch.setattr(api, 'pipeline_output_root', lambda *_: tmp_path)

    async def get_by_id(_db, _pipeline_id):
        return pipeline

    stored = {}

    async def setex(key, ttl, value):
        assert ttl == api.DOWNLOAD_TICKET_TTL_SECONDS
        stored[key] = value

    async def get(key):
        return stored.get(key)

    monkeypatch.setattr(api.sc_pipeline_crud, 'get_by_id', get_by_id)
    monkeypatch.setattr(api.redis_client, 'setex', setex)
    monkeypatch.setattr(api.redis_client, 'get', get)
    return tmp_path, pipeline, stored


@pytest.mark.anyio
async def test_large_file_ticket_streams_from_disk_without_reading_into_memory(ticket_setup):
    root, _pipeline, stored = ticket_setup
    file_path = root / '06-Cell_type_annotation' / 'result.h5ad'
    file_path.parent.mkdir()
    with file_path.open('wb') as output:
        output.seek(8 * 1024**3 - 1)
        output.write(b'\0')

    response = await api.create_pipeline_file_download_ticket(
        request=SimpleNamespace(user=SimpleNamespace(id=7)),
        db=None,
        pipeline_id=130,
        data=api.PipelineFileDownloadRequest(file_path='06-Cell_type_annotation/result.h5ad'),
    )
    download_url = response.data['download_url']
    assert len(stored) == 1
    ticket = json.loads(next(iter(stored.values())))
    assert ticket['user_id'] == 7
    assert ticket['file_path'] == '06-Cell_type_annotation/result.h5ad'

    result = await api.download_pipeline_file_with_ticket(
        db=None, pipeline_id=130, token=download_url.rsplit('/', 1)[1],
    )
    assert isinstance(result, FileResponse)
    assert result.path == str(file_path)
    assert result.headers['content-disposition'].startswith('attachment;')
    assert result.headers['cache-control'] == 'private, no-store'
    assert file_path.stat().st_size == 8 * 1024**3


@pytest.mark.anyio
async def test_ticket_requires_file_owner_and_stays_inside_pipeline_output(ticket_setup, tmp_path: Path):
    root, pipeline, stored = ticket_setup
    (root / 'report.rmd').write_text('report', encoding='utf-8')
    outsider = tmp_path.parent / 'outside-report.rmd'
    outsider.write_text('private', encoding='utf-8')

    with pytest.raises(HTTPException) as non_owner:
        await api.create_pipeline_file_download_ticket(
            request=SimpleNamespace(user=SimpleNamespace(id=8)),
            db=None, pipeline_id=130,
            data=api.PipelineFileDownloadRequest(file_path='report.rmd'),
        )
    assert non_owner.value.status_code == 404

    with pytest.raises(HTTPException) as traversal:
        await api.create_pipeline_file_download_ticket(
            request=SimpleNamespace(user=SimpleNamespace(id=7)),
            db=None, pipeline_id=130,
            data=api.PipelineFileDownloadRequest(file_path='../outside-report.rmd'),
        )
    assert traversal.value.status_code == 404
    assert not stored

    response = await api.create_pipeline_file_download_ticket(
        request=SimpleNamespace(user=SimpleNamespace(id=7)),
        db=None, pipeline_id=130,
        data=api.PipelineFileDownloadRequest(file_path='report.rmd'),
    )
    token = response.data['download_url'].rsplit('/', 1)[1]
    pipeline.user_id = 8
    with pytest.raises(HTTPException) as changed_owner:
        await api.download_pipeline_file_with_ticket(db=None, pipeline_id=130, token=token)
    assert changed_owner.value.status_code == 404

    stored.clear()
    with pytest.raises(HTTPException) as expired:
        await api.download_pipeline_file_with_ticket(db=None, pipeline_id=130, token=token)
    assert expired.value.status_code == 404


@pytest.mark.anyio
async def test_report_zip_ticket_returns_attachment_without_blob(ticket_setup, monkeypatch: pytest.MonkeyPatch):
    root, pipeline, _stored = ticket_setup
    pipeline.steps = []
    pipeline.metadata_json = {'project_id': 'SC-130'}
    zip_path = root / '.downloads' / 'sc_pipeline_results_abc.zip'
    zip_path.parent.mkdir()
    zip_path.write_bytes(b'zip')

    async def prepare_zip(_db, _pipeline_id, _user_id):
        return pipeline, zip_path

    monkeypatch.setattr(api, '_prepare_pipeline_results_zip', prepare_zip)
    response = await api.prepare_pipeline_results_download(
        request=SimpleNamespace(user=SimpleNamespace(id=7)), db=None, pipeline_id=130,
    )
    result = await api.download_pipeline_file_with_ticket(
        db=None, pipeline_id=130, token=response.data['download_url'].rsplit('/', 1)[1],
    )
    assert isinstance(result, FileResponse)
    assert result.path == str(zip_path)
    assert 'SC-130.zip' in result.headers['content-disposition']


@pytest.mark.anyio
async def test_legacy_ticket_stays_on_legacy_files_after_first_version_is_published(ticket_setup):
    root, pipeline, _ = ticket_setup
    original = root / 'table.csv'
    original.write_text('original result')
    response = await api.create_pipeline_file_download_ticket(
        SimpleNamespace(user=SimpleNamespace(id=7)), None, 130,
        api.PipelineFileDownloadRequest(file_path='table.csv'),
    )
    version = root / '.runs/new-version'
    version.mkdir(parents=True)
    (version / 'table.csv').write_text('new result')
    (version / '.output_manifest.json').write_text(json.dumps({'files': ['table.csv']}))
    pipeline.metadata_json['output_version'] = 'new-version'
    download = await api.download_pipeline_file_with_ticket(None, 130, response.data['download_url'].rsplit('/', 1)[1])
    assert Path(download.path).read_text() == 'original result'
