"""Execution locks: process-inheritable file lock and owner-token Redis locks."""

from __future__ import annotations

import fcntl
import uuid

from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

_RELEASE_LOCK_LUA = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('DEL', KEYS[1])
end
return 0
"""


@contextmanager
def execution_lock(root: Path) -> Generator[int, None, None]:
    """Non-blocking file lock inheritable by scientific subprocesses across worker restarts."""
    root.mkdir(parents=True, exist_ok=True)
    with (root / '.execution.lock').open('a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Closing our descriptor does not unlock a surviving child holding the same fd.
        yield handle.fileno()


@asynccontextmanager
async def redis_lock(key: str, *, ttl_seconds: int = 300) -> AsyncGenerator[bool, None]:
    """Owner-token safe async Redis distributed lock (never releases another holder's lock)."""
    from backend.database.redis import redis_client

    token = uuid.uuid4().hex
    acquired = bool(await redis_client.set(key, token, nx=True, ex=ttl_seconds))
    try:
        yield acquired
    finally:
        if acquired:
            try:
                await redis_client.eval(_RELEASE_LOCK_LUA, 1, key, token)
            except Exception:
                pass


@contextmanager
def sync_redis_lock(key: str, *, ttl_seconds: int = 300) -> Generator[bool, None, None]:
    """Owner-token safe synchronous Redis distributed lock for Celery workers."""
    from redis import Redis as SyncRedis

    from backend.core.conf import settings

    client = SyncRedis(
        host=settings.REDIS_HOST,
        port=settings.REDIS_PORT,
        password=settings.REDIS_PASSWORD,
        db=settings.REDIS_DATABASE,
        socket_timeout=settings.REDIS_TIMEOUT,
        socket_connect_timeout=settings.REDIS_TIMEOUT,
        decode_responses=True,
    )
    token = uuid.uuid4().hex
    acquired = False
    try:
        acquired = bool(client.set(key, token, nx=True, ex=ttl_seconds))
        yield acquired
    finally:
        if acquired:
            try:
                client.eval(_RELEASE_LOCK_LUA, 1, key, token)
            except Exception:
                pass
        client.close()
