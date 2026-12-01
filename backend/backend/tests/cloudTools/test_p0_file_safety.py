from pathlib import Path
from types import SimpleNamespace
import io
import importlib
import zipfile

import pytest

from backend.app.cloudTools.api.v1 import execute
from backend.app.cloudTools.service.user_file_service import UserFileService
from backend.common.exception.errors import PayloadTooLargeError




def test_static_file_path_must_stay_under_root(tmp_path: Path) -> None:
    root = tmp_path / 'tools'
    root.mkdir()
    safe_file = root / 'safe.rds'
    safe_file.write_text('ok', encoding='utf-8')

    assert execute._safe_resolve_file_under(root, 'safe.rds') == safe_file.resolve()
    assert execute._safe_resolve_file_under(root, '../secret.rds') is None


def test_temp_path_must_be_inside_user_temp_dir(tmp_path: Path) -> None:
    temp_dir = tmp_path / "temp"
    temp_dir.mkdir()
    sibling = tmp_path / "temp_evil" / "payload.rds"
    sibling.parent.mkdir()
    sibling.write_text("not really inside temp", encoding="utf-8")

    assert execute._safe_resolve_file_under(temp_dir, str(sibling)) is None


@pytest.mark.anyio
async def test_write_upload_rejects_files_over_limit_and_removes_partial_file(tmp_path: Path) -> None:
    class FakeUpload:
        filename = "too-large.csv"

        def __init__(self) -> None:
            self._chunks = [b"a" * 4, b"b" * 4]

        async def read(self, _size: int) -> bytes:
            return self._chunks.pop(0) if self._chunks else b""

    target = tmp_path / "too-large.csv"

    with pytest.raises(PayloadTooLargeError, match="文件大小超过限制"):
        await UserFileService._write_upload_file(FakeUpload(), target, max_size=6)

    assert not target.exists()


@pytest.mark.anyio
async def test_move_rejects_descendant_target_folder() -> None:
    service = UserFileService()

    folders = {
        1: SimpleNamespace(id=1, parent_id=None, type="folder", user_id=7),
        2: SimpleNamespace(id=2, parent_id=1, type="folder", user_id=7),
        3: SimpleNamespace(id=3, parent_id=2, type="folder", user_id=7),
    }

    async def get_folder(folder_id: int):
        return folders.get(folder_id)

    with pytest.raises(ValueError, match="不能移动到自己的子目录"):
        await service._ensure_not_descendant_target(
            user_id=7,
            folder_id=1,
            target_parent_id=3,
            get_folder=get_folder,
        )


@pytest.mark.anyio
async def test_upload_zip_creates_folder_and_extracted_file_records(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    user_file_module = importlib.import_module("backend.app.cloudTools.service.user_file_service")
    monkeypatch.setattr(user_file_module, "MEDIAN_DIR", tmp_path)

    class FakeDao:
        def __init__(self) -> None:
            self.next_id = 1
            self.records = []

        async def check_name_exists(self, *_args, **_kwargs) -> bool:
            return False

        async def lock_storage_usage(self, *_args, **_kwargs) -> int:
            return 0

        async def create(self, _db, data):
            record = SimpleNamespace(id=self.next_id, **data)
            self.next_id += 1
            self.records.append(record)
            return record

    class FakeUpload:
        filename = "sample.zip"

        def __init__(self, payload: bytes) -> None:
            self._payload = payload

        async def read(self, _size: int) -> bytes:
            payload, self._payload = self._payload, b""
            return payload

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("matrix/counts.tsv", "gene\tcell\n")
        zf.writestr("metadata.tsv", "cell\ttype\n")

    fake_dao = FakeDao()
    monkeypatch.setattr(user_file_module, "user_file_dao", fake_dao)

    from unittest.mock import AsyncMock

    folder = await UserFileService().upload_file(AsyncMock(), 7, FakeUpload(buffer.getvalue()))

    assert folder.name == "sample"
    assert folder.type == "folder"
    assert (tmp_path / "7" / "sample" / "matrix" / "counts.tsv").exists()
    assert [(record.name, record.type, record.parent_id) for record in fake_dao.records] == [
        ("sample", "folder", None),
        ("matrix", "folder", 1),
        ("counts.tsv", "file", 2),
        ("metadata.tsv", "file", 1),
    ]


def test_zip_archive_extracts_into_target_directory(tmp_path: Path) -> None:
    service = UserFileService()
    archive = tmp_path / "sample.zip"
    target = tmp_path / "sample"
    root = tmp_path

    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("matrix/counts.tsv", "gene\tcell\n")
        zf.writestr("metadata.tsv", "cell\ttype\n")

    files = service._extract_archive(archive, target, root=root)

    assert sorted(path.relative_to(target).as_posix() for path in files) == [
        "matrix/counts.tsv",
        "metadata.tsv",
    ]
    assert (target / "matrix" / "counts.tsv").read_text(encoding="utf-8") == "gene\tcell\n"


def test_zip_archive_rejects_path_traversal(tmp_path: Path) -> None:
    service = UserFileService()
    archive = tmp_path / "evil.zip"
    target = tmp_path / "evil"

    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("../escape.txt", "nope")

    with pytest.raises(ValueError, match="archive path"):
        service._extract_archive(archive, target, root=tmp_path)

    assert not (tmp_path / "escape.txt").exists()


def test_rar_archive_requires_available_extractor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service = UserFileService()
    archive = tmp_path / "sample.rar"
    archive.write_bytes(b"not a real rar")
    user_file_module = importlib.import_module("backend.app.cloudTools.service.user_file_service")

    monkeypatch.setattr(user_file_module.shutil, "which", lambda _: None)
    monkeypatch.setattr(user_file_module.settings, 'UPLOAD_ARCHIVE_ALLOW_RAR', True)

    with pytest.raises(ValueError, match="RAR extractor"):
        service._extract_archive(archive, tmp_path / "sample", root=tmp_path)
