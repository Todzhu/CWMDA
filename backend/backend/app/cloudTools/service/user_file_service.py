"""用户文件服务层"""

import os
import re
import shutil
import mimetypes
import subprocess
import tarfile
import zipfile
from uuid import uuid4
from pathlib import Path
from typing import Any, Awaitable, Callable

import anyio
from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.cloudTools.crud.crud_user_file import user_file_dao
from backend.app.cloudTools.model import UserFile
from backend.common.exception.errors import PayloadTooLargeError
from backend.common.log import log
from backend.common.storage import get_median_dir
from backend.core.conf import settings


# 用户文件存储根目录
MEDIAN_DIR = get_median_dir()

ARCHIVE_SUFFIXES = ('.tar.gz', '.tar.bz2', '.tar.xz', '.tgz', '.tbz2', '.txz', '.zip', '.rar')
RESERVED_ROOT_NAMES = {'tasks', 'temp', 'sc-pipeline', 'reporting', '.trash'}


class UserFileService:
    """用户文件服务"""

    @staticmethod
    def _get_user_root(user_id: int) -> Path:
        """获取用户根目录"""
        return MEDIAN_DIR / str(user_id)

    @staticmethod
    def _validate_name(name: str) -> None:
        """验证文件名，防止路径遍历"""
        if not name or name == '.' or '..' in name or '/' in name or '\\' in name or '\x00' in name:
            raise ValueError('无效的文件名')
        # 禁止特殊字符
        invalid_chars = '<>:"|?*'
        if any(c in name for c in invalid_chars):
            raise ValueError('文件名包含非法字符')

    def _resolve_cloud_path(self, user_id: int, storage_path: str) -> Path:
        root = self._get_user_root(user_id).resolve()
        relative = Path(storage_path or '')
        if relative.is_absolute():
            raise ValueError('无效的路径')
        target = (root / relative).resolve()
        try:
            parts = target.relative_to(root).parts
        except ValueError as exc:
            raise ValueError('无效的路径') from exc
        if not parts or parts[0] in RESERVED_ROOT_NAMES:
            raise ValueError('不能访问系统存储目录')
        return target

    @staticmethod
    async def _write_upload_file(
        file: Any,
        file_path: Path,
        max_size: int,
        *,
        quota_remaining: int | None = None,
    ) -> int:
        """Stream an upload to disk with a hard size limit and partial-file cleanup."""
        size = 0
        created = False
        try:
            async with await anyio.open_file(file_path, 'xb') as f:
                created = True
                while chunk := await file.read(1024 * 1024):
                    size += len(chunk)
                    if size > max_size:
                        raise PayloadTooLargeError(msg=f'文件大小超过限制（最大 {max_size} 字节）')
                    if quota_remaining is not None and size > quota_remaining:
                        raise PayloadTooLargeError(msg='用户存储空间不足')
                    await f.write(chunk)
        except BaseException:
            if created:
                with anyio.CancelScope(shield=True):
                    await anyio.Path(file_path).unlink(missing_ok=True)
            raise
        return size

    @staticmethod
    def _archive_suffix(filename: str) -> str | None:
        lower_name = filename.lower()
        for suffix in ARCHIVE_SUFFIXES:
            if lower_name.endswith(suffix):
                return suffix
        return None

    @classmethod
    def _is_archive(cls, filename: str) -> bool:
        return cls._archive_suffix(filename) is not None

    @classmethod
    def _archive_folder_name(cls, filename: str) -> str:
        suffix = cls._archive_suffix(filename)
        if suffix is None:
            return Path(filename).stem
        return filename[: -len(suffix)] or Path(filename).stem or 'archive'

    def _safe_archive_output_path(self, member_name: str, target_dir: Path, root: Path) -> Path:
        normalized = member_name.replace('\\', '/').strip('/')
        parts = [part for part in normalized.split('/') if part and part != '.']
        if not parts or any(part == '..' for part in parts):
            raise ValueError('invalid archive path')
        for part in parts:
            self._validate_name(part)

        target_root = target_dir.resolve()
        user_root = root.resolve()
        output_path = (target_root / Path(*parts)).resolve()
        if not output_path.is_relative_to(target_root) or not output_path.is_relative_to(user_root):
            raise ValueError('invalid archive path')
        return output_path

    def _extract_archive(
        self,
        archive_path: Path,
        target_dir: Path,
        *,
        root: Path,
        max_extracted_size: int | None = None,
    ) -> list[Path]:
        """Extract a supported archive and return extracted file paths."""
        suffix = self._archive_suffix(archive_path.name)
        if suffix is None:
            raise ValueError('不支持的压缩文件类型')

        extracted_limit = min(
            settings.UPLOAD_ARCHIVE_MAX_EXTRACTED_SIZE,
            max_extracted_size if max_extracted_size is not None else settings.UPLOAD_ARCHIVE_MAX_EXTRACTED_SIZE,
        )
        if extracted_limit <= 0:
            raise PayloadTooLargeError(msg='用户存储空间不足')

        target_dir.mkdir(parents=True, exist_ok=True)
        if suffix == '.zip':
            return self._extract_zip_archive(archive_path, target_dir, root=root, max_extracted_size=extracted_limit)
        if suffix in {'.tar.gz', '.tar.bz2', '.tar.xz', '.tgz', '.tbz2', '.txz'}:
            return self._extract_tar_archive(archive_path, target_dir, root=root, max_extracted_size=extracted_limit)
        if suffix == '.rar':
            if not settings.UPLOAD_ARCHIVE_ALLOW_RAR:
                raise ValueError('RAR 压缩包上传已禁用')
            return self._extract_rar_archive(archive_path, target_dir, root=root, max_extracted_size=extracted_limit)
        raise ValueError('不支持的压缩文件类型')

    @staticmethod
    def _validate_archive_ratio(uncompressed_size: int, archive_size: int) -> None:
        if uncompressed_size <= 0:
            return
        ratio = uncompressed_size / max(archive_size, 1)
        if ratio > settings.UPLOAD_ARCHIVE_MAX_COMPRESSION_RATIO:
            raise PayloadTooLargeError(msg='压缩包压缩比超过安全限制')

    @staticmethod
    def _copy_bounded_stream(
        source: Any, target: Any, *, remaining_budget: int, overflow_message: str = '压缩包解压后大小超过限制',
    ) -> int:
        written = 0
        while chunk := source.read(1024 * 1024):
            written += len(chunk)
            if written > remaining_budget:
                raise PayloadTooLargeError(msg=overflow_message)
            target.write(chunk)
        return written

    def _extract_zip_archive(
        self,
        archive_path: Path,
        target_dir: Path,
        *,
        root: Path,
        max_extracted_size: int,
    ) -> list[Path]:
        extracted: list[Path] = []
        actual_extracted_total = 0
        with zipfile.ZipFile(archive_path) as archive:
            all_infos = archive.infolist()
            if len(all_infos) > settings.UPLOAD_ARCHIVE_MAX_FILE_COUNT:
                raise PayloadTooLargeError(msg='压缩包内文件数量超过限制')
            file_infos = [info for info in all_infos if not info.is_dir()]
            total_size = sum(info.file_size for info in file_infos)
            if total_size > max_extracted_size:
                raise PayloadTooLargeError(msg='压缩包解压后大小超过限制')
            self._validate_archive_ratio(total_size, archive_path.stat().st_size)
            for info in file_infos:
                output_path = self._safe_archive_output_path(info.filename, target_dir, root)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, output_path.open('wb') as target:
                    actual_extracted_total += self._copy_bounded_stream(
                        source,
                        target,
                        remaining_budget=max_extracted_size - actual_extracted_total,
                    )
                extracted.append(output_path)
            self._validate_archive_ratio(actual_extracted_total, archive_path.stat().st_size)
        return extracted

    def _extract_tar_archive(
        self,
        archive_path: Path,
        target_dir: Path,
        *,
        root: Path,
        max_extracted_size: int,
    ) -> list[Path]:
        extracted: list[Path] = []
        actual_extracted_total = 0
        with tarfile.open(archive_path, mode='r:*') as archive:
            members = archive.getmembers()
            if len(members) > settings.UPLOAD_ARCHIVE_MAX_FILE_COUNT:
                raise PayloadTooLargeError(msg='压缩包内文件数量超过限制')
            file_members = [member for member in members if member.isfile()]
            total_size = sum(member.size for member in file_members)
            if total_size > max_extracted_size:
                raise PayloadTooLargeError(msg='压缩包解压后大小超过限制')
            self._validate_archive_ratio(total_size, archive_path.stat().st_size)
            for member in members:
                if member.isdir():
                    self._safe_archive_output_path(member.name, target_dir, root).mkdir(parents=True, exist_ok=True)
                    continue
                if not member.isfile():
                    raise ValueError('压缩包包含不支持的链接或特殊文件')

                output_path = self._safe_archive_output_path(member.name, target_dir, root)
                source = archive.extractfile(member)
                if source is None:
                    continue
                output_path.parent.mkdir(parents=True, exist_ok=True)
                with source, output_path.open('wb') as target:
                    actual_extracted_total += self._copy_bounded_stream(
                        source,
                        target,
                        remaining_budget=max_extracted_size - actual_extracted_total,
                    )
                extracted.append(output_path)
            self._validate_archive_ratio(actual_extracted_total, archive_path.stat().st_size)
        return extracted

    def _extract_rar_archive(
        self,
        archive_path: Path,
        target_dir: Path,
        *,
        root: Path,
        max_extracted_size: int,
    ) -> list[Path]:
        extractor = shutil.which('7z') or shutil.which('7za')
        if not extractor:
            raise ValueError('RAR extractor unavailable; please install 7z/7za on the server')

        try:
            from backend.utils.process_env import sanitized_subprocess_env

            subprocess.run(
                [extractor, 'x', '-y', f'-o{target_dir}', str(archive_path)],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=sanitized_subprocess_env(),
            )
        except subprocess.CalledProcessError as exc:
            raise ValueError(f'RAR 解压失败: {exc.stderr or exc.stdout or exc}') from exc
        files = self._collect_extracted_files(target_dir, root=root, max_extracted_size=max_extracted_size)
        total_size = sum(path.stat().st_size for path in files)
        self._validate_archive_ratio(total_size, archive_path.stat().st_size)
        return files

    def _collect_extracted_files(
        self,
        target_dir: Path,
        *,
        root: Path,
        max_extracted_size: int,
    ) -> list[Path]:
        files: list[Path] = []
        total_size = 0
        target_root = target_dir.resolve()
        user_root = root.resolve()
        for path in target_root.rglob('*'):
            resolved = path.resolve()
            if not resolved.is_relative_to(target_root) or not resolved.is_relative_to(user_root):
                raise ValueError('invalid archive path')
            if path.is_file():
                files.append(path)
                total_size += path.stat().st_size
                if len(files) > settings.UPLOAD_ARCHIVE_MAX_FILE_COUNT:
                    raise PayloadTooLargeError(msg='压缩包内文件数量超过限制')
                if total_size > max_extracted_size:
                    raise PayloadTooLargeError(msg='压缩包解压后大小超过限制')
        return files

    async def get_files(
        self,
        db: AsyncSession,
        user_id: int,
        parent_id: int | None = None,
        keyword: str | None = None,
    ) -> tuple[list[UserFile], int]:
        """获取文件列表"""
        files = await user_file_dao.get_list(
            db, user_id=user_id, parent_id=parent_id, keyword=keyword
        )
        return files, len(files)

    @staticmethod
    def _validate_declared_upload_size(file: Any, *, quota_remaining: int | None = None) -> None:
        declared_size = getattr(file, 'size', None)
        if not isinstance(declared_size, int) or declared_size < 0:
            return
        if declared_size > settings.UPLOAD_FILE_SIZE_MAX:
            raise PayloadTooLargeError(msg=f'文件大小超过限制（最大 {settings.UPLOAD_FILE_SIZE_MAX} 字节）')
        if quota_remaining is not None and declared_size > quota_remaining:
            raise PayloadTooLargeError(msg='用户存储空间不足')

    @staticmethod
    async def _remaining_storage_quota(db: AsyncSession, user_id: int) -> int:
        used = await user_file_dao.lock_storage_usage(db, user_id)
        return max(settings.USER_STORAGE_QUOTA_BYTES - used, 0)

    async def create_folder(
        self,
        db: AsyncSession,
        user_id: int,
        name: str,
        parent_id: int | None = None,
    ) -> UserFile:
        """创建文件夹"""
        self._validate_name(name)

        # 检查同名文件夹
        if await user_file_dao.check_name_exists(db, user_id, parent_id, name):
            raise ValueError(f'文件夹 "{name}" 已存在')

        # 计算 storage_path
        storage_path = await self._build_storage_path(db, user_id, parent_id, name)

        # 创建物理目录
        user_root = self._get_user_root(user_id)
        folder_path = user_root / storage_path
        try:
            folder_path.mkdir(parents=True, exist_ok=False)
        except FileExistsError as exc:
            raise ValueError('目录已存在，请刷新后重试') from exc

        # 创建数据库记录
        try:
            return await user_file_dao.create(db, {
                'user_id': user_id,
                'name': name,
                'type': 'folder',
                'parent_id': parent_id,
                'storage_path': storage_path,
            })
        except BaseException:
            folder_path.rmdir()
            raise

    async def upload_file(
        self,
        db: AsyncSession,
        user_id: int,
        file: UploadFile,
        parent_id: int | None = None,
    ) -> UserFile:
        """上传文件"""
        filename = file.filename or 'unnamed'
        self._validate_name(filename)
        quota_remaining = await self._remaining_storage_quota(db, user_id)
        self._validate_declared_upload_size(file, quota_remaining=quota_remaining)

        if self._is_archive(filename):
            return await self._upload_archive_file(
                db,
                user_id,
                file,
                parent_id,
                filename,
                quota_remaining=quota_remaining,
            )

        # 自动重命名处理
        filename = await self._resolve_name_conflict(db, user_id, parent_id, filename)

        # 计算 storage_path
        storage_path = await self._build_storage_path(db, user_id, parent_id, filename)

        # 确保用户目录存在
        user_root = self._get_user_root(user_id)
        user_root.mkdir(parents=True, exist_ok=True)

        # 写入文件（1MB 分块）
        file_path = user_root / storage_path
        file_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            size = await self._write_upload_file(
                file,
                file_path,
                max_size=settings.UPLOAD_FILE_SIZE_MAX,
                quota_remaining=quota_remaining,
            )
        except FileExistsError as exc:
            raise ValueError('同名文件正在上传，请刷新后重试') from exc
        try:
            mime_type, _ = mimetypes.guess_type(filename)
            record = await user_file_dao.create(db, {
                'user_id': user_id,
                'name': filename,
                'type': 'file',
                'parent_id': parent_id,
                'size': size,
                'storage_path': storage_path,
                'mime_type': mime_type,
            })
            await db.commit()
            return record
        except BaseException:
            await anyio.Path(file_path).unlink(missing_ok=True)
            raise

    async def _upload_archive_file(
        self,
        db: AsyncSession,
        user_id: int,
        file: UploadFile,
        parent_id: int | None,
        filename: str,
        *,
        quota_remaining: int,
    ) -> UserFile:
        folder_name = self._archive_folder_name(filename)
        self._validate_name(folder_name)
        folder_name = await self._resolve_name_conflict(db, user_id, parent_id, folder_name)
        storage_path = await self._build_storage_path(db, user_id, parent_id, folder_name)

        user_root = self._get_user_root(user_id)
        user_root.mkdir(parents=True, exist_ok=True)
        folder_path = user_root / storage_path
        archive_suffix = self._archive_suffix(filename) or '.archive'
        archive_path = folder_path.parent / f'.{folder_path.name}.{uuid4().hex}.uploading{archive_suffix}'

        # Only the request that created the directory may remove it on failure.
        try:
            folder_path.mkdir(parents=True, exist_ok=False)
        except FileExistsError as exc:
            raise ValueError('同名目录正在上传，请刷新后重试') from exc
        try:
            await self._write_upload_file(
                file,
                archive_path,
                max_size=settings.UPLOAD_FILE_SIZE_MAX,
                quota_remaining=quota_remaining,
            )
            await anyio.to_thread.run_sync(
                lambda: self._extract_archive(
                    archive_path,
                    folder_path,
                    root=user_root,
                    max_extracted_size=quota_remaining,
                )
            )

            folder = await user_file_dao.create(db, {
                'user_id': user_id,
                'name': folder_name,
                'type': 'folder',
                'parent_id': parent_id,
                'storage_path': storage_path,
            })
            await self._create_directory_records(
                db,
                user_id=user_id,
                parent_id=folder.id,
                directory=folder_path,
                root=user_root,
            )
            await db.commit()
            return folder
        except BaseException:
            await anyio.to_thread.run_sync(shutil.rmtree, folder_path, True)
            raise
        finally:
            await anyio.Path(archive_path).unlink(missing_ok=True)

    async def get_file_for_download(
        self,
        db: AsyncSession,
        user_id: int,
        file_id: int,
    ) -> tuple[Path, str, str | None]:
        """获取下载文件信息"""
        file = await user_file_dao.get_by_id(db, file_id)
        if not file or file.user_id != user_id:
            raise ValueError('文件不存在')
        if file.type == 'folder':
            raise ValueError('暂不支持下载文件夹')

        file_path = self._resolve_cloud_path(user_id, file.storage_path)

        if not file_path.exists():
            raise ValueError('物理文件不存在')

        return file_path, file.name, file.mime_type

    async def get_example_file_by_path(
        self,
        user_id: int,
        storage_path: str,
    ) -> tuple[Path, str, str | None]:
        """通过相对 storage_path 获取当前用户目录中的文件。"""
        if not storage_path or Path(storage_path).is_absolute():
            raise ValueError('无效的路径')

        file_path = self._resolve_cloud_path(user_id, storage_path)

        if not file_path.exists():
            raise ValueError('文件不存在')

        if not file_path.is_file():
            raise ValueError('不是有效文件')

        # 获取文件名和 MIME 类型
        filename = file_path.name
        mime_type, _ = mimetypes.guess_type(filename)

        return file_path, filename, mime_type

    async def rename(
        self,
        db: AsyncSession,
        user_id: int,
        file_id: int,
        new_name: str,
    ) -> UserFile:
        """重命名文件/文件夹"""
        self._validate_name(new_name)

        file = await user_file_dao.get_by_id(db, file_id)
        if not file or file.user_id != user_id:
            raise ValueError('文件不存在')

        # 检查同名冲突
        if await user_file_dao.check_name_exists(
            db, user_id, file.parent_id, new_name, exclude_id=file_id
        ):
            raise ValueError(f'"{new_name}" 已存在')

        old_storage_path = file.storage_path
        old_path = self._resolve_cloud_path(user_id, old_storage_path)

        # 计算新的 storage_path
        new_storage_path = await self._build_storage_path(db, user_id, file.parent_id, new_name)
        new_path = self._resolve_cloud_path(user_id, new_storage_path)

        # 物理重命名
        renamed_on_disk = False
        if old_path.exists():
            await anyio.to_thread.run_sync(old_path.rename, new_path)
            renamed_on_disk = True

        # 更新数据库（失败时回滚磁盘重命名）
        try:
            await user_file_dao.update(db, file_id, {
                'name': new_name,
                'storage_path': new_storage_path,
            })

            # 如果是文件夹，需要递归更新子项的 storage_path
            if file.type == 'folder':
                await self._update_children_paths(db, user_id, file_id, old_storage_path, new_storage_path)

            if hasattr(db, 'flush'):
                await db.flush()
        except Exception:
            if renamed_on_disk and new_path.exists() and not old_path.exists():
                await anyio.to_thread.run_sync(new_path.rename, old_path)
            raise

        await db.refresh(file)
        return file

    async def move(
        self,
        db: AsyncSession,
        user_id: int,
        file_id: int,
        target_parent_id: int | None,
    ) -> UserFile:
        """移动文件/文件夹"""
        file = await user_file_dao.get_by_id(db, file_id)
        if not file or file.user_id != user_id:
            raise ValueError('文件不存在')

        # 不能移动到自身
        if file.type == 'folder' and target_parent_id == file_id:
            raise ValueError('不能移动到自身')

        # 检查目标目录
        if target_parent_id is not None:
            target_folder = await user_file_dao.get_by_id(db, target_parent_id)
            if not target_folder or target_folder.user_id != user_id:
                raise ValueError('目标文件夹不存在')
            if target_folder.type != 'folder':
                raise ValueError('目标不是文件夹')

        if file.type == 'folder':
            await self._ensure_not_descendant_target(
                user_id=user_id,
                folder_id=file_id,
                target_parent_id=target_parent_id,
                get_folder=lambda folder_id: user_file_dao.get_by_id(db, folder_id),
            )

        # 检查名称冲突
        if await user_file_dao.check_name_exists(db, user_id, target_parent_id, file.name):
            raise ValueError(f'目标目录下已存在 "{file.name}"')

        old_path = self._resolve_cloud_path(user_id, file.storage_path)

        # 计算新的 storage_path
        new_storage_path = await self._build_storage_path(db, user_id, target_parent_id, file.name)
        new_path = self._resolve_cloud_path(user_id, new_storage_path)

        # 物理移动
        moved_on_disk = False
        if old_path.exists():
            new_path.parent.mkdir(parents=True, exist_ok=True)
            await anyio.to_thread.run_sync(shutil.move, str(old_path), str(new_path))
            moved_on_disk = True

        old_storage_path = file.storage_path

        # 更新数据库（失败时回滚磁盘移动）
        try:
            await user_file_dao.update(db, file_id, {
                'parent_id': target_parent_id,
                'storage_path': new_storage_path,
            })

            # 如果是文件夹，递归更新子项路径
            if file.type == 'folder':
                await self._update_children_paths(db, user_id, file_id, old_storage_path, new_storage_path)

            if hasattr(db, 'flush'):
                await db.flush()
        except Exception:
            if moved_on_disk and new_path.exists() and not old_path.exists():
                old_path.parent.mkdir(parents=True, exist_ok=True)
                await anyio.to_thread.run_sync(shutil.move, str(new_path), str(old_path))
            raise

        await db.refresh(file)
        return file

    async def delete(
        self,
        db: AsyncSession,
        user_id: int,
        file_id: int,
    ) -> None:
        """删除文件/文件夹，并提交数据库与磁盘变更。"""
        await self.batch_delete(db, user_id, [file_id])

    async def batch_delete(
        self,
        db: AsyncSession,
        user_id: int,
        ids: list[int],
    ) -> None:
        """Validate the whole batch, stage files, then commit before physical deletion."""
        files = []
        for file_id in sorted(set(ids)):
            file = await user_file_dao.get_by_id(db, file_id, for_update=True)
            if not file or file.user_id != user_id:
                raise ValueError('文件不存在')
            files.append((file_id, self._resolve_cloud_path(user_id, file.storage_path)))
        if not files:
            return

        root = self._get_user_root(user_id).resolve()
        trash = root / '.trash' / uuid4().hex
        moved = []
        try:
            # A selected parent already contains its selected descendants.
            for _, path in sorted(files, key=lambda item: len(item[1].parts)):
                if any(path.is_relative_to(source) for source, _ in moved) or not path.exists():
                    continue
                target = trash / path.relative_to(root)
                target.parent.mkdir(parents=True, exist_ok=True)
                path.rename(target)
                moved.append((path, target))
            for file_id, _ in files:
                await user_file_dao.delete(db, file_id)
            await db.commit()
        except BaseException:
            with anyio.CancelScope(shield=True):
                try:
                    await db.rollback()
                finally:
                    for source, target in reversed(moved):
                        if source.exists():
                            raise RuntimeError(f'删除回滚路径已被占用，原文件保留在 {target}')
                        target.rename(source)
            raise

        if trash.exists():
            try:
                await anyio.to_thread.run_sync(shutil.rmtree, trash)
            except OSError:
                log.exception('文件记录已删除，临时删除目录清理失败：{}', trash)

    async def _build_storage_path(
        self,
        db: AsyncSession,
        user_id: int,
        parent_id: int | None,
        name: str,
    ) -> str:
        """构建存储路径"""
        self._validate_name(name)
        storage_path = name
        if parent_id is not None:
            parent = await user_file_dao.get_by_id(db, parent_id)
            if not parent or parent.user_id != user_id or parent.type != 'folder':
                raise ValueError('父文件夹不存在')
            storage_path = f'{parent.storage_path}/{name}'
        self._resolve_cloud_path(user_id, storage_path)
        return storage_path

    async def _create_directory_records(
        self,
        db: AsyncSession,
        *,
        user_id: int,
        parent_id: int,
        directory: Path,
        root: Path,
    ) -> None:
        children = sorted(directory.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower()))
        for child in children:
            storage_path = child.relative_to(root).as_posix()
            if child.is_dir():
                record = await user_file_dao.create(db, {
                    'user_id': user_id,
                    'name': child.name,
                    'type': 'folder',
                    'parent_id': parent_id,
                    'storage_path': storage_path,
                })
                await self._create_directory_records(db, user_id=user_id, parent_id=record.id, directory=child, root=root)
            elif child.is_file():
                mime_type, _ = mimetypes.guess_type(child.name)
                await user_file_dao.create(db, {
                    'user_id': user_id,
                    'name': child.name,
                    'type': 'file',
                    'parent_id': parent_id,
                    'size': child.stat().st_size,
                    'storage_path': storage_path,
                    'mime_type': mime_type,
                })

    async def _resolve_name_conflict(
        self,
        db: AsyncSession,
        user_id: int,
        parent_id: int | None,
        filename: str,
    ) -> str:
        """处理文件名冲突，自动追加编号"""
        if not await user_file_dao.check_name_exists(db, user_id, parent_id, filename):
            return filename

        base, ext = os.path.splitext(filename)
        counter = 1
        while await user_file_dao.check_name_exists(
            db, user_id, parent_id, f'{base}_{counter}{ext}'
        ):
            counter += 1
        return f'{base}_{counter}{ext}'

    async def _ensure_not_descendant_target(
        self,
        *,
        user_id: int,
        folder_id: int,
        target_parent_id: int | None,
        get_folder: Callable[[int], Awaitable[Any]],
    ) -> None:
        """Reject moving a folder into itself or any descendant folder."""
        current_id = target_parent_id
        seen: set[int] = set()

        while current_id is not None:
            if current_id == folder_id:
                raise ValueError('不能移动到自己的子目录')
            if current_id in seen:
                raise ValueError('目标文件夹层级异常')
            seen.add(current_id)

            folder = await get_folder(current_id)
            if not folder or folder.user_id != user_id:
                raise ValueError('目标文件夹不存在')
            if folder.type != 'folder':
                raise ValueError('目标不是文件夹')
            current_id = folder.parent_id

    async def _update_children_paths(
        self,
        db: AsyncSession,
        user_id: int,
        folder_id: int,
        old_prefix: str,
        new_prefix: str,
    ) -> None:
        """递归更新子项的 storage_path"""
        children = await user_file_dao.get_children(db, folder_id)
        for child in children:
            old_child_path = child.storage_path
            new_child_path = str(Path(new_prefix) / Path(old_child_path).relative_to(old_prefix))
            await user_file_dao.update(db, child.id, {'storage_path': new_child_path})
            if child.type == 'folder':
                await self._update_children_paths(
                    db, user_id, child.id, old_child_path, new_child_path
                )

    async def get_storage_usage(
        self,
        db: AsyncSession,
        user_id: int,
    ) -> dict:
        """获取用户存储用量"""
        used = await user_file_dao.get_total_size(db, user_id)
        quota = settings.USER_STORAGE_QUOTA_BYTES
        percent = round(used / quota * 100, 1) if quota > 0 else 0
        return {'used': used, 'quota': quota, 'percent': min(percent, 100)}

    async def get_all_folders(
        self,
        db: AsyncSession,
        user_id: int,
    ) -> list[UserFile]:
        """获取用户的所有文件夹"""
        return await user_file_dao.get_all_folders(db, user_id=user_id)

    async def save_directory_files_to_mydata(
        self,
        db: AsyncSession,
        user_id: int,
        source_files: list[tuple[str, Path, int]],
        folder_name: str,
        parent_id: int | None = None,
    ) -> dict[str, int | str]:
        """Copy analysis output files into a dedicated folder under the user's MyData quota."""
        total_size = sum(size for _, _, size in source_files)
        quota_remaining = await self._remaining_storage_quota(db, user_id)
        if total_size > quota_remaining:
            raise PayloadTooLargeError(msg='用户存储空间不足，无法保存结果文件')

        safe_folder = re.sub(r'[\\/:*?"<>|]+', '_', (folder_name or '').strip()).strip('. ') or 'analysis_results'
        resolved_folder_name = await self._resolve_name_conflict(db, user_id, parent_id, safe_folder)
        folder = await self.create_folder(db, user_id, resolved_folder_name, parent_id)
        user_root = self._get_user_root(user_id).resolve()
        target_folder_path = self._resolve_cloud_path(user_id, folder.storage_path).resolve()

        copy_pairs: list[tuple[Path, Path, int]] = []
        file_records: list[dict] = []
        try:
            subfolders_cache: dict[str, int] = {'': folder.id}
            for rel_name, src_path, size in source_files:
                rel_obj = Path(rel_name)
                cur_parent_id = folder.id
                if len(rel_obj.parts) > 1:
                    acc_parts: list[str] = []
                    for part in rel_obj.parts[:-1]:
                        acc_parts.append(part)
                        rel_dir_key = '/'.join(acc_parts)
                        if rel_dir_key not in subfolders_cache:
                            sub_storage = f'{folder.storage_path}/{rel_dir_key}'
                            sub_record = await user_file_dao.create(db, {
                                'user_id': user_id,
                                'name': part,
                                'type': 'folder',
                                'parent_id': cur_parent_id,
                                'storage_path': sub_storage,
                            })
                            subfolders_cache[rel_dir_key] = sub_record.id
                        cur_parent_id = subfolders_cache[rel_dir_key]

                dst_path = (target_folder_path / rel_obj).resolve()
                if not dst_path.is_relative_to(target_folder_path):
                    raise ValueError('无效的结果文件路径')
                copy_pairs.append((src_path, dst_path, size))
                mime_type, _ = mimetypes.guess_type(rel_obj.name)
                file_records.append({
                    'user_id': user_id,
                    'name': rel_obj.name,
                    'type': 'file',
                    'parent_id': cur_parent_id,
                    'size': size,
                    'storage_path': dst_path.relative_to(user_root).as_posix(),
                    'mime_type': mime_type,
                })

            def _copy_all() -> None:
                for src_path, dst_path, size in copy_pairs:
                    dst_path.parent.mkdir(parents=True, exist_ok=True)
                    with src_path.open('rb') as source, dst_path.open('xb') as target:
                        written = self._copy_bounded_stream(
                            source, target, remaining_budget=size, overflow_message='结果文件在保存期间增大，请重试',
                        )
                    if written != size:
                        raise ValueError('结果文件在保存期间发生变化，请重试')

            await anyio.to_thread.run_sync(_copy_all)
            for rec in file_records:
                await user_file_dao.create(db, rec)
            await db.commit()
        except BaseException:
            await anyio.to_thread.run_sync(shutil.rmtree, target_folder_path, True)
            await db.rollback()
            raise

        return {
            'folder_id': folder.id,
            'folder_name': folder.name,
            'saved_count': len(file_records),
            'total_size': total_size,
        }


user_file_service: UserFileService = UserFileService()
