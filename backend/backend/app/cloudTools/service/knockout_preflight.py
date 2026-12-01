"""Bounded, read-only checks in the tool's own R environment, before task creation."""
import asyncio
import json
import os
import signal
import tempfile
import time
from collections import OrderedDict
from pathlib import Path

from backend.app.task.tasks.r_script_runner import build_command
from backend.common.exception import errors
from backend.core.conf import settings
from backend.core.path_conf import TOOLS_DIR
from backend.utils.process_env import sanitized_subprocess_env

PARAMETERS = ('ko_gene', 'celltype_col', 'celltype', 'min_cells', 'max_cells', 'nComp')
_cache: OrderedDict[tuple, tuple[float, dict]] = OrderedDict()
_slots = asyncio.Semaphore(2)
CACHE_TTL = 300
CACHE_LIMIT = 128


def is_knockout_tool(tool) -> bool:
    return str(getattr(tool, 'script_path', '') or '').replace('\\', '/').endswith(
        'scRNA/scTenifoldKnk/scripts/scTenifoldKnk.R'
    )


def _cache_key(tool, path: Path, params: dict, user_id: int) -> tuple:
    stat = path.stat()
    scripts = TOOLS_DIR / 'common' / 'scripts'
    version = tuple((scripts / name).stat().st_mtime_ns for name in (
        'knockout_input.R', 'preflight_knockout.R', 'analysis_utils.R',
    ))
    return (
        user_id, str(path.resolve()), stat.st_size, stat.st_mtime_ns, version,
        getattr(tool, 'env_type', None), json.dumps(getattr(tool, 'env_config', None), sort_keys=True),
        json.dumps(params, sort_keys=True),
    )


def _cached(key: tuple) -> dict | None:
    entry = _cache.get(key)
    if entry and time.monotonic() - entry[0] < CACHE_TTL:
        _cache.move_to_end(key)
        return entry[1]
    _cache.pop(key, None)
    return None


async def check_knockout_input(tool, path: Path, params: dict, *, user_id: int) -> dict:
    relevant = {key: params[key] for key in PARAMETERS if params.get(key) not in (None, '')}
    key = _cache_key(tool, path, relevant, user_id)
    cached = _cached(key)
    if cached is not None:
        return cached
    # Recheck inside the bounded section: concurrent identical checks can reuse a finished result.
    async with _slots:
        cached = _cached(key)
        if cached is not None:
            return cached
        with tempfile.TemporaryDirectory(prefix='fba-knockout-preflight-') as directory:
            command = build_command(
                tool, str(TOOLS_DIR / 'common' / 'scripts' / 'preflight_knockout.R'),
                {'input': str(path)}, relevant, directory,
            )
            env = sanitized_subprocess_env(single_thread=True)
            process = None
            try:
                process = await asyncio.create_subprocess_exec(
                    *command, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
                    env=env, start_new_session=True,
                )
                _, _stderr = await asyncio.wait_for(
                    process.communicate(), timeout=settings.ANALYSIS_PREVIEW_TIMEOUT_SECONDS,
                )
                if process.returncode:
                    raise errors.ServerError(msg='表达预检查未能完成，请确认文件格式和分析环境后重试')
                result = json.loads((Path(directory) / 'preflight.json').read_text())
                if not isinstance(result.get('passed'), bool):
                    raise ValueError('Invalid preflight result')
            except asyncio.TimeoutError as exc:
                raise errors.ServerError(msg='表达预检查超时，请稍后重试；任务尚未提交') from exc
            except (OSError, ValueError) as exc:
                raise errors.ServerError(msg='表达预检查暂不可用，请稍后重试；任务尚未提交') from exc
            finally:
                if process is not None and process.returncode is None:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    await process.wait()
            try:
                unchanged = key == _cache_key(tool, path, relevant, user_id)
            except OSError:
                unchanged = False
            if not unchanged:
                raise errors.RequestError(msg='文件在检查期间发生变化，请重新检查；任务尚未提交')
            _cache[key] = (time.monotonic(), result)
            while len(_cache) > CACHE_LIMIT:
                _cache.popitem(last=False)
            return result
