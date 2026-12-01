from __future__ import annotations

import asyncio
import time

from collections.abc import Awaitable, Callable, Iterable
from contextlib import suppress
from pathlib import Path

import anyio

from sqlalchemy import select

from backend.common.log import log
from backend.common.observability.prometheus import (
    PROMETHEUS_APP_NAME,
    PROMETHEUS_TEMP_STORAGE_BYTES_GAUGE,
    PROMETHEUS_TEMP_STORAGE_FILES_GAUGE,
)
from backend.common.storage import get_median_dir
from backend.core.conf import settings
from backend.database.db import async_db_session

ActivePathsProvider = Callable[[], Awaitable[set[str]]]


class TemporaryFileManager:
    """Own and clean per-user temporary upload files."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = (base_dir or get_median_dir()).resolve()
        self._cleanup_task: asyncio.Task | None = None

    def user_temp_dir(self, user_id: int) -> Path:
        return self.base_dir / str(user_id) / 'temp'

    def cleanup_expired_sync(
        self,
        active_paths: Iterable[str | Path] = (),
        *,
        now: float | None = None,
    ) -> dict[str, int]:
        current_time = time.time() if now is None else now
        active = {Path(path).resolve() for path in active_paths}
        removed_files = 0
        reclaimed_bytes = 0

        if self.base_dir.exists():
            for temp_dir in self.base_dir.glob('*/temp'):
                if not temp_dir.is_dir() or temp_dir.is_symlink():
                    continue
                for path in temp_dir.iterdir():
                    if path.is_dir() and not path.is_symlink():
                        continue
                    try:
                        stat = path.lstat()
                        resolved = path.resolve()
                    except OSError:
                        continue
                    if resolved in active or current_time - stat.st_mtime < settings.TEMP_FILE_TTL_SECONDS:
                        continue
                    try:
                        path.unlink(missing_ok=True)
                    except OSError:
                        continue
                    removed_files += 1
                    reclaimed_bytes += stat.st_size

        stats = self.storage_stats_sync()
        stats.update(removed_files=removed_files, reclaimed_bytes=reclaimed_bytes)
        self._set_metrics(stats)
        return stats

    def storage_stats_sync(self) -> dict[str, int]:
        total_bytes = 0
        total_files = 0
        if self.base_dir.exists():
            for temp_dir in self.base_dir.glob('*/temp'):
                if not temp_dir.is_dir() or temp_dir.is_symlink():
                    continue
                for path in temp_dir.iterdir():
                    if path.is_dir() and not path.is_symlink():
                        continue
                    with suppress(OSError):
                        total_bytes += path.lstat().st_size
                        total_files += 1
        return {'total_bytes': total_bytes, 'total_files': total_files}

    @staticmethod
    def _set_metrics(stats: dict[str, int]) -> None:
        PROMETHEUS_TEMP_STORAGE_BYTES_GAUGE.labels(app_name=PROMETHEUS_APP_NAME).set(stats['total_bytes'])
        PROMETHEUS_TEMP_STORAGE_FILES_GAUGE.labels(app_name=PROMETHEUS_APP_NAME).set(stats['total_files'])

    async def cleanup_expired(self, active_paths: Iterable[str | Path] = ()) -> dict[str, int]:
        return await anyio.to_thread.run_sync(self.cleanup_expired_sync, active_paths)

    def start(self, active_paths_provider: ActivePathsProvider) -> None:
        if self._cleanup_task and not self._cleanup_task.done():
            return
        self._cleanup_task = asyncio.create_task(self._cleanup_loop(active_paths_provider))

    async def stop(self) -> None:
        if not self._cleanup_task:
            return
        self._cleanup_task.cancel()
        with suppress(asyncio.CancelledError):
            await self._cleanup_task
        self._cleanup_task = None

    async def _cleanup_loop(self, active_paths_provider: ActivePathsProvider) -> None:
        while True:
            try:
                active_paths = await active_paths_provider()
                stats = await self.cleanup_expired(active_paths)
                from backend.app.scPipeline.service.download_cache import cleanup_expired_downloads
                await cleanup_expired_downloads(dry_run=False)
                if stats['removed_files']:
                    log.info(
                        f'临时文件清理完成：removed={stats["removed_files"]}, '
                        f'reclaimed_bytes={stats["reclaimed_bytes"]}'
                    )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.exception(f'临时文件清理失败：{exc!s}')
            await asyncio.sleep(settings.TEMP_FILE_CLEANUP_INTERVAL_SECONDS)


async def get_active_temp_paths() -> set[str]:
    from backend.app.cloudTools.model import AnalysisTask

    async with async_db_session() as db:
        result = await db.execute(
            select(AnalysisTask.input_files).where(AnalysisTask.status.in_(('pending', 'running', 'cancelling')))
        )
        paths: set[str] = set()
        for input_files in result.scalars().all():
            paths.update(path for path in (input_files or {}).values() if isinstance(path, str))
        return paths


temp_file_manager = TemporaryFileManager()
