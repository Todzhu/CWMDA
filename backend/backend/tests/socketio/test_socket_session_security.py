import json

from types import SimpleNamespace
from typing import Any

import pytest

from backend.app.task import actions as task_actions
from backend.common.exception.errors import TokenError
from backend.common.socketio import actions as socket_actions
from backend.common.socketio import server as socket_server


class FakeSio:
    def __init__(self) -> None:
        self.sessions = {}
        self.rooms = []
        self.emits = []

    async def save_session(self, sid: str, session: dict) -> None:
        self.sessions[sid] = session

    async def get_session(self, sid: str) -> dict:
        return self.sessions[sid]

    async def enter_room(self, sid: str, room: str) -> None:
        self.rooms.append((sid, room))

    async def emit(self, event: str, data: Any, *, to: str | None = None) -> None:
        self.emits.append((event, data, to))


class FakeRedis:
    def __init__(self) -> None:
        self.values = {}
        self.sets = {}

    async def setex(self, key: str, _ttl: int, value: str) -> None:
        self.values[key] = value

    async def get(self, key: str) -> str | None:
        return self.values.get(key)

    async def delete(self, *keys: str) -> None:
        for key in keys:
            self.values.pop(key, None)
            self.sets.pop(key, None)

    async def sadd(self, key: str, *values: str) -> None:
        self.sets.setdefault(key, set()).update(values)

    async def srem(self, key: str, *values: str) -> None:
        self.sets.setdefault(key, set()).difference_update(values)

    async def scard(self, key: str) -> int:
        return len(self.sets.get(key, set()))

    async def expire(self, _key: str, _ttl: int) -> bool:
        return True


@pytest.mark.anyio
async def test_fixed_internal_marker_no_longer_bypasses_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fail_auth(_token: str) -> None:  # noqa: RUF029
        raise AssertionError('invalid token must fail before authentication')

    def reject_decode(_token: str) -> None:
        raise TokenError

    monkeypatch.setattr(socket_server, 'jwt_decode', reject_decode)
    monkeypatch.setattr(socket_server, 'jwt_authentication', fail_auth)

    assert await socket_server.connect('sid-1', {}, {'token': 'internal', 'session_uuid': 'session-1'}) is False


@pytest.mark.anyio
async def test_websocket_rejects_mismatched_session_uuid(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        socket_server,
        'jwt_decode',
        lambda _token: SimpleNamespace(session_uuid='token-session'),
    )

    assert await socket_server.connect('sid-1', {}, {'token': 'token', 'session_uuid': 'other-session'}) is False


@pytest.mark.anyio
async def test_connect_records_sid_and_enters_user_room(monkeypatch: pytest.MonkeyPatch) -> None:
    sio = FakeSio()
    redis = FakeRedis()
    monkeypatch.setattr(socket_server, 'sio', sio)
    monkeypatch.setattr(socket_server, 'redis_client', redis)
    monkeypatch.setattr(socket_server, 'jwt_decode', lambda _token: SimpleNamespace(session_uuid='session-1'))
    monkeypatch.setattr(
        socket_server,
        'jwt_authentication',
        lambda _token: _async_value(SimpleNamespace(id=7, is_superuser=False)),
    )

    assert await socket_server.connect('sid-1', {}, {'token': 'token', 'session_uuid': 'session-1'}) is True
    assert sio.rooms == [('sid-1', 'user:7')]
    assert redis.sets[socket_server.settings.TOKEN_ONLINE_REDIS_PREFIX] == {'session-1'}
    assert redis.sets[f'{socket_server.settings.TOKEN_ONLINE_REDIS_PREFIX}:session:session-1'] == {'sid-1'}


@pytest.mark.anyio
async def test_disconnect_removes_only_exact_sid_and_last_session(monkeypatch: pytest.MonkeyPatch) -> None:
    redis = FakeRedis()
    monkeypatch.setattr(socket_server, 'redis_client', redis)
    global_key = socket_server.settings.TOKEN_ONLINE_REDIS_PREFIX
    member_key = f'{global_key}:session:session-1'
    redis.sets[global_key] = {'session-1', 'session-2'}
    redis.sets[member_key] = {'sid-1', 'sid-2'}
    for sid in ('sid-1', 'sid-2'):
        redis.values[f'{socket_server.settings.WS_SESSION_REDIS_PREFIX}:sid:{sid}'] = json.dumps(
            {'user_id': 7, 'session_uuid': 'session-1'}
        )

    await socket_server.disconnect('sid-1')
    assert redis.sets[member_key] == {'sid-2'}
    assert redis.sets[global_key] == {'session-1', 'session-2'}

    await socket_server.disconnect('sid-2')
    assert 'session-1' not in redis.sets[global_key]
    assert redis.sets[global_key] == {'session-2'}


@pytest.mark.anyio
async def test_task_notification_targets_user_room(monkeypatch: pytest.MonkeyPatch) -> None:
    sio = FakeSio()
    monkeypatch.setattr(socket_actions, 'sio', sio)

    await socket_actions.task_notification(7, 'done')

    assert sio.emits == [('task_notification', {'msg': 'done'}, 'user:7')]


@pytest.mark.anyio
async def test_worker_status_event_rejects_non_superuser(monkeypatch: pytest.MonkeyPatch) -> None:
    sio = FakeSio()
    sio.sessions['sid-1'] = {'user_id': 7, 'is_superuser': False}
    monkeypatch.setattr(task_actions, 'sio', sio)

    await task_actions.task_worker_status('sid-1', None)

    assert sio.emits == [('task_worker_status', {'error': 'Forbidden'}, 'sid-1')]


async def _async_value(value: Any) -> Any:  # noqa: RUF029
    return value
