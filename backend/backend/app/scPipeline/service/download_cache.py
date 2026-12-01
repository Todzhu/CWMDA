import asyncio
import os
import shutil
import time
from pathlib import Path

from sqlalchemy import select

from backend.app.scPipeline.crud import sc_pipeline_crud
from backend.app.scPipeline.model import ScPipeline
from backend.app.scPipeline.service.execution_state import ACTIVE_STATUSES
from backend.common.execution.locks import execution_lock
from backend.common.log import log
from backend.core.conf import settings
from backend.core.path_conf import BASE_PATH
from backend.database.db import async_db_session

DOWNLOAD_CACHE_TTL_SECONDS = 14 * 24 * 60 * 60
STALE_RUN_TTL_SECONDS = 7 * 24 * 60 * 60
DEFAULT_KEEP_RUN_VERSIONS = 2


def _collect_run_symlinks_under(search_root: Path, resolved_runs_dir: Path, *, skip_name: str | None = None) -> set[str]:
    referenced: set[str] = set()
    if not search_root.is_dir() or search_root.is_symlink():
        return referenced
    for dirpath, dirnames, filenames in os.walk(search_root, followlinks=False):
        current = Path(dirpath)
        if skip_name and current == search_root and skip_name in dirnames:
            dirnames.remove(skip_name)
        for name in (*dirnames, *filenames):
            entry = current / name
            if not entry.is_symlink():
                continue
            try:
                target = entry.resolve()
            except (OSError, RuntimeError):  # Broken or cyclic symlink on older Python versions.
                continue
            if target.is_relative_to(resolved_runs_dir):
                rel = target.relative_to(resolved_runs_dir)
                if rel.parts:
                    referenced.add(rel.parts[0])
    return referenced


def _referenced_run_versions(runs_dir: Path, seed_versions: set[str], *, root: Path | None = None) -> set[str]:
    """Return seed_versions plus every .runs/<version> transitively referenced by symlinks."""
    resolved_runs_dir = runs_dir.resolve()
    protected: set[str] = set()
    initial = {version for version in seed_versions if version}
    if root is not None:
        initial |= _collect_run_symlinks_under(root, resolved_runs_dir, skip_name='.runs')
    queue = list(initial)
    while queue:
        version = queue.pop()
        if version in protected:
            continue
        protected.add(version)
        run_path = runs_dir / version
        if not run_path.is_dir() or run_path.is_symlink():
            continue
        for target_version in _collect_run_symlinks_under(run_path, resolved_runs_dir):
            if target_version not in protected:
                queue.append(target_version)
    return protected


def expired_run_versions(
    root: Path,
    *,
    protected_versions: set[str],
    keep_recent: int = DEFAULT_KEEP_RUN_VERSIONS,
    now: float | None = None,
    min_age_seconds: float = 0,
) -> list[Path]:
    """List unreferenced .runs/<version> directories eligible for pruning."""
    runs_dir = root / '.runs'
    if not runs_dir.is_dir() or runs_dir.is_symlink():
        return []
    effective_protected = _referenced_run_versions(runs_dir, protected_versions, root=root)
    candidates = [
        path
        for path in runs_dir.iterdir()
        if path.is_dir() and not path.is_symlink() and path.name not in effective_protected
    ]
    candidates.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    kept_recent = candidates[: max(0, keep_recent)]
    if kept_recent:
        # Also protect any ancestor runs symlinked by the recent runs we keep.
        effective_protected = _referenced_run_versions(
            runs_dir,
            effective_protected | {path.name for path in kept_recent},
        )
    current_time = time.time() if now is None else now
    return [
        path
        for path in candidates[max(0, keep_recent) :]
        if path.name not in effective_protected
        and (min_age_seconds <= 0 or current_time - path.stat().st_mtime > min_age_seconds)
    ]


def _directory_bytes(root: Path) -> int:
    total = 0
    for path in root.rglob('*'):
        if path.is_file() and not path.is_symlink():
            try:
                total += path.stat().st_size
            except OSError:
                continue
    return total


def _is_pipeline_results_archive(path: Path) -> bool:
    name = path.name
    return name == 'sc_pipeline_results.zip' or (
        name.startswith('sc_pipeline_results_') and name.endswith('.zip')
    )


def expired_downloads(
    root: Path,
    *,
    current_task_id: str | None = None,
    now: float,
    current_version: str | None = None,
) -> list[Path]:
    """Return pipeline result zip caches whose mtime exceeds DOWNLOAD_CACHE_TTL_SECONDS."""
    _ = current_task_id, current_version  # Kept for caller compatibility; downloads refresh mtime via touch().
    caches = [root / '.downloads']
    runs = root / '.runs'
    if runs.is_dir() and not runs.is_symlink():
        caches.extend(run / '.downloads' for run in runs.iterdir() if run.is_dir() and not run.is_symlink())
    archives = sorted(
        (
            path
            for cache in caches
            if cache.is_dir() and not cache.is_symlink()
            for path in cache.iterdir()
            if _is_pipeline_results_archive(path) and path.is_file() and not path.is_symlink()
        ),
        key=lambda path: path.stat().st_mtime,
    )
    return [path for path in archives if now - path.stat().st_mtime > DOWNLOAD_CACHE_TTL_SECONDS]


async def cleanup_expired_downloads(
    *,
    dry_run: bool = True,
    keep_recent_runs: int = DEFAULT_KEEP_RUN_VERSIONS,
    prune_stale_runs: bool = True,
    stale_run_ttl_seconds: float = STALE_RUN_TTL_SECONDS,
) -> list[dict]:
    """Clean expired result zip caches and unreferenced stale .runs directories."""
    candidates: list[dict] = []
    removed_zips = 0
    removed_runs = 0
    reclaimed_bytes = 0
    now = time.time()
    async with async_db_session() as db:
        ids = (await db.execute(select(ScPipeline.id))).scalars().all()
        for pipeline_id in ids:
            pipeline = await sc_pipeline_crud.get_by_id(db, pipeline_id, for_update=True)
            if not pipeline or pipeline.status in ACTIVE_STATUSES or any(step.status in ACTIVE_STATUSES for step in pipeline.steps):
                await db.commit()
                continue
            configured_median = (settings.MEDIAN_DIR or '').strip()
            median_dir = Path(configured_median) if configured_median else BASE_PATH / 'median'
            root = median_dir / str(pipeline.user_id) / 'sc-pipeline' / str(pipeline.id)
            if not root.resolve().is_relative_to(median_dir.resolve()):
                await db.commit()
                continue
            current_version = (pipeline.metadata_json or {}).get('output_version')
            protected_versions = {
                v
                for v in (
                    current_version,
                    *(step.result_version for step in pipeline.steps),
                    *(step.task_id for step in pipeline.steps),
                )
                if v
            }
            last_step = max(pipeline.steps, key=lambda step: step.step_index, default=None)
            paths = await asyncio.to_thread(
                expired_downloads,
                root,
                current_task_id=last_step.task_id if last_step else None,
                now=now,
                current_version=current_version,
            )
            for path in paths:
                size = path.stat().st_size
                candidates.append({'path': str(path), 'bytes': size, 'kind': 'zip'})
                if not dry_run:
                    await asyncio.to_thread(path.unlink, missing_ok=True)
                    removed_zips += 1
                    reclaimed_bytes += size

            runs_dir = root / '.runs'
            if runs_dir.is_dir() and not runs_dir.is_symlink():
                try:
                    with execution_lock(root):
                        stale_runs = await asyncio.to_thread(
                            expired_run_versions,
                            root,
                            protected_versions=protected_versions,
                            keep_recent=keep_recent_runs,
                            now=now,
                            min_age_seconds=stale_run_ttl_seconds,
                        )
                        resolved_runs_dir = runs_dir.resolve()
                        for run_dir in stale_runs:
                            if not run_dir.is_dir() or run_dir.is_symlink():
                                continue
                            if run_dir.resolve().parent != resolved_runs_dir:
                                continue
                            size = await asyncio.to_thread(_directory_bytes, run_dir)
                            candidates.append({'path': str(run_dir), 'bytes': size, 'kind': 'run_version'})
                            if not dry_run and prune_stale_runs:
                                await asyncio.to_thread(shutil.rmtree, run_dir)
                                removed_runs += 1
                                reclaimed_bytes += size
                except BlockingIOError:
                    pass
            await db.commit()
    if not dry_run and (removed_zips or removed_runs):
        log.info(
            f'单细胞缓存清理完成：removed_zips={removed_zips}, '
            f'removed_runs={removed_runs}, reclaimed_bytes={reclaimed_bytes}'
        )
    return candidates
