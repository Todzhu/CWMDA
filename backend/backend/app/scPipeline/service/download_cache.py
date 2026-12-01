import asyncio
import os
import time
from pathlib import Path

from sqlalchemy import select

from backend.app.scPipeline.crud import sc_pipeline_crud
from backend.app.scPipeline.model import ScPipeline
from backend.app.scPipeline.service.execution_state import ACTIVE_STATUSES
from backend.common.execution.locks import execution_lock
from backend.core.conf import settings
from backend.core.path_conf import BASE_PATH
from backend.database.db import async_db_session

DOWNLOAD_CACHE_TTL_SECONDS = 14 * 24 * 60 * 60
DEFAULT_KEEP_RUN_VERSIONS = 2


def _referenced_run_versions(runs_dir: Path, seed_versions: set[str]) -> set[str]:
    """Return seed_versions plus every .runs/<version> transitively referenced by symlinks."""
    resolved_runs_dir = runs_dir.resolve()
    protected: set[str] = set()
    queue = [version for version in seed_versions if version]
    while queue:
        version = queue.pop()
        if version in protected:
            continue
        protected.add(version)
        run_path = runs_dir / version
        if not run_path.is_dir() or run_path.is_symlink():
            continue
        for dirpath, dirnames, filenames in os.walk(run_path, followlinks=False):
            current = Path(dirpath)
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
                        target_version = rel.parts[0]
                        if target_version not in protected:
                            queue.append(target_version)
    return protected


def expired_run_versions(
    root: Path,
    *,
    protected_versions: set[str],
    keep_recent: int = DEFAULT_KEEP_RUN_VERSIONS,
) -> list[Path]:
    """List older run directories for review. Published outputs may still link to them."""
    runs_dir = root / '.runs'
    if not runs_dir.is_dir() or runs_dir.is_symlink():
        return []
    effective_protected = _referenced_run_versions(runs_dir, protected_versions)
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
            runs_dir, effective_protected | {path.name for path in kept_recent},
        )
    return [path for path in candidates[max(0, keep_recent) :] if path.name not in effective_protected]


def _directory_bytes(root: Path) -> int:
    total = 0
    for path in root.rglob('*'):
        if path.is_file() and not path.is_symlink():
            try:
                total += path.stat().st_size
            except OSError:
                continue
    return total


def expired_downloads(root: Path, *, current_task_id: str | None, now: float, current_version: str | None = None) -> list[Path]:
    caches = [root / '.downloads']
    runs = root / '.runs'
    if runs.is_dir() and not runs.is_symlink():
        caches.extend(run / '.downloads' for run in runs.iterdir() if run.is_dir() and not run.is_symlink())
    archives = sorted(
        (path for cache in caches if cache.is_dir() and not cache.is_symlink()
         for path in cache.glob('sc_pipeline_results_*.zip') if path.is_file() and not path.is_symlink()),
        key=lambda path: path.stat().st_mtime,
    )
    current_cache = (root / '.runs' / current_version if current_version else root) / '.downloads'
    return [path for path in archives[:-1]
            if not (path.parent == current_cache and (current_version or path.name == f'sc_pipeline_results_{current_task_id}.zip'))
            and now - path.stat().st_mtime > DOWNLOAD_CACHE_TTL_SECONDS]


async def cleanup_expired_downloads(*, dry_run: bool = True, keep_recent_runs: int = DEFAULT_KEEP_RUN_VERSIONS) -> list[dict]:
    """Expire download archives. Older analysis runs are only reported, even when removing archives."""
    candidates = []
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
                now=time.time(),
                current_version=current_version,
            )
            for path in paths:
                candidates.append({'path': str(path), 'bytes': path.stat().st_size, 'kind': 'zip'})
                if not dry_run:
                    await asyncio.to_thread(path.unlink, missing_ok=True)

            # Published views can link to files in older runs beyond the retention window.
            stale_runs = await asyncio.to_thread(
                expired_run_versions,
                root,
                protected_versions=protected_versions,
                keep_recent=keep_recent_runs,
            )
            if stale_runs:
                try:
                    with execution_lock(root):
                        for run_dir in stale_runs:
                            size = await asyncio.to_thread(_directory_bytes, run_dir)
                            candidates.append({'path': str(run_dir), 'bytes': size, 'kind': 'run_version'})
                except BlockingIOError:
                    pass
            await db.commit()
    return candidates
