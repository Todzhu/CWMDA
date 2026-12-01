import importlib
import io
import zipfile

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from backend.app.cloudTools.api.v1 import execute
from backend.app.cloudTools.service.user_file_service import UserFileService
from backend.common.exception.errors import PayloadTooLargeError

user_file_module = importlib.import_module('backend.app.cloudTools.service.user_file_service')


class FakeUpload:
    def __init__(self, payload: bytes, *, filename: str = 'data.csv', declared_size: int | None = None) -> None:
        self.filename = filename
        self.size = len(payload) if declared_size is None else declared_size
        self._payload = payload
        self.read_calls = 0

    async def read(self, _size: int) -> bytes:
        self.read_calls += 1
        payload, self._payload = self._payload, b''
        return payload


@pytest.mark.anyio
async def test_stream_limit_raises_413_and_removes_partial_file(tmp_path: Path) -> None:
    target = tmp_path / 'too-large.csv'

    with pytest.raises(PayloadTooLargeError) as exc_info:
        await UserFileService._write_upload_file(FakeUpload(b'12345'), target, max_size=4)

    assert exc_info.value.code == 413
    assert not target.exists()


@pytest.mark.anyio
async def test_user_quota_rejects_upload_before_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    upload = FakeUpload(b'12345')

    class FakeDao:
        @staticmethod
        async def lock_storage_usage(_db: Any, _user_id: int) -> int:
            return 8

    monkeypatch.setattr(user_file_module, 'MEDIAN_DIR', tmp_path)
    monkeypatch.setattr(user_file_module, 'user_file_dao', FakeDao())
    monkeypatch.setattr(user_file_module.settings, 'USER_STORAGE_QUOTA_BYTES', 10)

    with pytest.raises(PayloadTooLargeError, match='存储空间不足'):
        await UserFileService().upload_file(None, 7, upload)

    assert upload.read_calls == 0


@pytest.mark.anyio
async def test_failed_database_create_removes_uploaded_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeDao:
        @staticmethod
        async def lock_storage_usage(_db: Any, _user_id: int) -> int:
            return 0

        @staticmethod
        async def check_name_exists(*_args: Any, **_kwargs: Any) -> bool:
            return False

        @staticmethod
        async def create(_db: Any, _data: dict) -> None:
            raise RuntimeError('database unavailable')

    monkeypatch.setattr(user_file_module, 'MEDIAN_DIR', tmp_path)
    monkeypatch.setattr(user_file_module, 'user_file_dao', FakeDao())

    with pytest.raises(RuntimeError, match='database unavailable'):
        await UserFileService().upload_file(None, 7, FakeUpload(b'content'))

    assert not (tmp_path / '7' / 'data.csv').exists()


def test_zip_bomb_compression_ratio_is_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    archive_path = tmp_path / 'bomb.zip'
    with zipfile.ZipFile(archive_path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('payload.txt', b'0' * 100_000)

    monkeypatch.setattr(user_file_module.settings, 'UPLOAD_ARCHIVE_MAX_COMPRESSION_RATIO', 2)

    with pytest.raises(PayloadTooLargeError, match='压缩比'):
        UserFileService()._extract_archive(archive_path, tmp_path / 'out', root=tmp_path)


def test_archive_respects_remaining_user_quota(tmp_path: Path) -> None:
    archive_path = tmp_path / 'sample.zip'
    with zipfile.ZipFile(archive_path, 'w') as archive:
        archive.writestr('payload.txt', b'12345')

    with pytest.raises(PayloadTooLargeError, match='解压后大小'):
        UserFileService()._extract_archive(
            archive_path,
            tmp_path / 'out',
            root=tmp_path,
            max_extracted_size=4,
        )


@pytest.mark.anyio
async def test_failed_archive_upload_removes_folder_and_temporary_archive(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('payload.txt', b'x' * 1_000)

    class FakeDao:
        @staticmethod
        async def lock_storage_usage(_db: Any, _user_id: int) -> int:
            return 0

        @staticmethod
        async def check_name_exists(*_args: Any, **_kwargs: Any) -> bool:
            return False

    monkeypatch.setattr(user_file_module, 'MEDIAN_DIR', tmp_path)
    monkeypatch.setattr(user_file_module, 'user_file_dao', FakeDao())
    monkeypatch.setattr(user_file_module.settings, 'USER_STORAGE_QUOTA_BYTES', 500)

    with pytest.raises(PayloadTooLargeError):
        await UserFileService().upload_file(None, 7, FakeUpload(buffer.getvalue(), filename='sample.zip'))

    assert not (tmp_path / '7' / 'sample').exists()
    assert not list((tmp_path / '7').glob('.*.uploading*'))


@pytest.mark.anyio
async def test_temp_quota_rejects_upload_and_returns_413(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    median_dir = tmp_path / 'median'
    temp_dir = median_dir / '7' / 'temp'
    temp_dir.mkdir(parents=True)
    (temp_dir / 'existing.bin').write_bytes(b'1234')
    upload = FakeUpload(b'5')
    monkeypatch.setattr(execute, 'MEDIAN_DIR', median_dir)
    monkeypatch.setattr(execute.settings, 'USER_TEMP_STORAGE_QUOTA_BYTES', 4)

    with pytest.raises(PayloadTooLargeError) as exc_info:
        await execute.upload_temp_file(SimpleNamespace(user=SimpleNamespace(id=7)), upload)

    assert exc_info.value.code == 413
    assert upload.read_calls == 0


def test_inline_file_contents_use_aggregate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(execute.settings, 'ANALYSIS_INLINE_CONTENT_SIZE_MAX', 5)

    with pytest.raises(PayloadTooLargeError) as exc_info:
        execute._validate_inline_file_contents({'a': '123', 'b': '456'})

    assert exc_info.value.code == 413


def test_inline_file_content_key_cannot_traverse() -> None:
    with pytest.raises(Exception, match='文件参数名称不合法'):
        execute._validate_inline_file_contents({'../../escape': 'data'})
