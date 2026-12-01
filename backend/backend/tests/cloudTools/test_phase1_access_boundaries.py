import importlib

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from fastapi import HTTPException

from backend.app.cloudTools.api.v1 import cloud_tool, my_data
from backend.app.scPipeline.api.v1 import sc_pipeline

user_file_service_module = importlib.import_module('backend.app.cloudTools.service.user_file_service')


@pytest.mark.anyio
async def test_pipeline_file_rejects_non_owner(monkeypatch: pytest.MonkeyPatch) -> None:
    async def get_by_id(_db: Any, _pipeline_id: int) -> SimpleNamespace:  # noqa: RUF029
        return SimpleNamespace(id=17, user_id=7)

    monkeypatch.setattr(sc_pipeline.sc_pipeline_crud, 'get_by_id', get_by_id)

    with pytest.raises(HTTPException) as exc_info:
        await sc_pipeline.get_pipeline_file(
            request=SimpleNamespace(user=SimpleNamespace(id=8)),
            db=None,
            pipeline_id=17,
            file_path='report.html',
        )

    assert exc_info.value.status_code == 404


@pytest.mark.anyio
async def test_pipeline_html_is_sandboxed_and_downloaded(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    report = tmp_path / 'report.html'
    report.write_text('<script>alert(1)</script>', encoding='utf-8')

    async def get_by_id(_db: Any, _pipeline_id: int) -> SimpleNamespace:  # noqa: RUF029
        return SimpleNamespace(id=17, user_id=7)

    class FakeRunner:
        def __init__(self, *_args: Any) -> None:
            pass

        @staticmethod
        def resolve_output_file(_file_path: str) -> Path:
            return report

    monkeypatch.setattr(sc_pipeline.sc_pipeline_crud, 'get_by_id', get_by_id)
    monkeypatch.setattr(sc_pipeline, 'ScanpyPipelineRunner', FakeRunner)

    response = await sc_pipeline.get_pipeline_file(
        request=SimpleNamespace(user=SimpleNamespace(id=7)),
        db=None,
        pipeline_id=17,
        file_path='report.html',
    )

    assert response.headers['content-disposition'].startswith('attachment;')
    assert response.headers['content-security-policy'].startswith('sandbox;')


@pytest.mark.anyio
async def test_example_file_rejects_user_id_mismatch() -> None:
    with pytest.raises(HTTPException) as exc_info:
        await my_data.download_example_file(
            request=SimpleNamespace(user=SimpleNamespace(id=8)),
            user_id=7,
            path='private/result.csv',
        )

    assert exc_info.value.status_code == 404


@pytest.mark.anyio
async def test_user_example_html_is_sandboxed_and_downloaded(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    report = tmp_path / 'report.html'
    report.write_text('<script>alert(1)</script>', encoding='utf-8')

    async def get_file(_user_id: int, _path: str) -> tuple[Path, str, str]:  # noqa: RUF029
        return report, report.name, 'text/html'

    monkeypatch.setattr(my_data.user_file_service, 'get_example_file_by_path', get_file)

    response = await my_data.download_example_file(
        request=SimpleNamespace(user=SimpleNamespace(id=7)),
        user_id=7,
        path='report.html',
    )

    assert response.headers['content-disposition'].startswith('attachment;')
    assert response.headers['content-security-policy'].startswith('sandbox;')


@pytest.mark.anyio
async def test_preview_path_rejects_absolute_path_outside_current_user_temp(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    median_dir = tmp_path / 'median'
    allowed_temp = median_dir / '7' / 'temp'
    allowed_temp.mkdir(parents=True)
    outside = tmp_path / 'private.rds'
    outside.write_bytes(b'private')
    monkeypatch.setattr(cloud_tool, 'MEDIAN_DIR', median_dir)

    with pytest.raises(HTTPException) as exc_info:
        await cloud_tool._resolve_preview_path(None, user_id=7, file_url=str(outside))

    assert exc_info.value.status_code == 400


@pytest.mark.anyio
async def test_preview_path_allows_current_user_temp_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    median_dir = tmp_path / 'median'
    preview_file = median_dir / '7' / 'temp' / 'sample.rds'
    preview_file.parent.mkdir(parents=True)
    preview_file.write_bytes(b'preview')
    monkeypatch.setattr(cloud_tool, 'MEDIAN_DIR', median_dir)

    resolved = await cloud_tool._resolve_preview_path(None, user_id=7, file_url=str(preview_file))

    assert resolved == preview_file.resolve()


@pytest.mark.anyio
async def test_preview_cloud_file_query_is_scoped_to_current_user() -> None:
    class EmptyResult:
        @staticmethod
        def scalar_one_or_none() -> None:
            return None

    class InspectingDb:
        async def execute(self, statement: Any) -> EmptyResult:
            assert 7 in statement.compile().params.values()
            return EmptyResult()

    with pytest.raises(HTTPException) as exc_info:
        await cloud_tool._resolve_preview_path(
            InspectingDb(),
            user_id=7,
            file_url='/api/v1/sys/my-data/download/23',
        )

    assert exc_info.value.status_code == 404


@pytest.mark.anyio
async def test_example_file_rejects_symlink_escape(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    median_dir = tmp_path / 'median'
    user_root = median_dir / '7'
    user_root.mkdir(parents=True)
    outside = tmp_path / 'outside.csv'
    outside.write_text('private', encoding='utf-8')
    (user_root / 'linked.csv').symlink_to(outside)
    monkeypatch.setattr(user_file_service_module, 'MEDIAN_DIR', median_dir)

    with pytest.raises(ValueError, match='无效的路径'):
        await user_file_service_module.UserFileService().get_example_file_by_path(7, 'linked.csv')
