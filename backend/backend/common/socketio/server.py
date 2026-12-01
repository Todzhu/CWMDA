import json
import urllib.parse
import uuid

import socketio

from starlette_context import request_cycle_context

from backend.common.log import log
from backend.common.security.jwt import jwt_authentication, jwt_decode
from backend.core.conf import settings
from backend.database.redis import redis_client

# 创建 Socket.IO 服务器实例
sio = socketio.AsyncServer(
    client_manager=socketio.AsyncRedisManager(
        f'redis://:{urllib.parse.quote(settings.REDIS_PASSWORD)}@{settings.REDIS_HOST}:{settings.REDIS_PORT}/{settings.REDIS_DATABASE}',
    ),
    async_mode='asgi',
    cors_allowed_origins=settings.CORS_ALLOWED_ORIGINS,
    cors_credentials=True,
    namespaces=['/ws'],
)


@sio.event
async def connect(sid, environ, auth) -> bool:
    """Socket 连接事件"""
    if not auth:
        log.error('WebSocket 连接失败：无授权')
        return False

    session_uuid = auth.get('session_uuid')
    token = auth.get('token')
    if not token or not session_uuid:
        log.error('WebSocket 连接失败：授权失败，请检查')
        return False

    try:
        with request_cycle_context({settings.TRACE_ID_REQUEST_HEADER_KEY: uuid.uuid4().hex}):
            token_payload = jwt_decode(token)
            if token_payload.session_uuid != session_uuid:
                log.info('WebSocket 连接失败：会话标识不匹配')
                return False
            user = await jwt_authentication(token)
        session = {
            'user_id': user.id,
            'session_uuid': session_uuid,
            'is_superuser': bool(user.is_superuser),
        }
        await sio.save_session(sid, session)
        await sio.enter_room(sid, f'user:{user.id}')
        await redis_client.setex(
            f'{settings.WS_SESSION_REDIS_PREFIX}:sid:{sid}',
            settings.TOKEN_EXPIRE_SECONDS,
            json.dumps(session),
        )
        online_session_key = f'{settings.TOKEN_ONLINE_REDIS_PREFIX}:session:{session_uuid}'
        await redis_client.sadd(online_session_key, sid)
        await redis_client.expire(online_session_key, settings.TOKEN_EXPIRE_SECONDS)
        await redis_client.sadd(settings.TOKEN_ONLINE_REDIS_PREFIX, session_uuid)
    except Exception as e:
        log.info(f'WebSocket 连接失败：{e!s}')
        return False
    return True


@sio.event
async def disconnect(sid) -> None:
    """Socket 断开连接事件"""
    sid_key = f'{settings.WS_SESSION_REDIS_PREFIX}:sid:{sid}'
    raw_session = await redis_client.get(sid_key)
    if not raw_session:
        return
    try:
        session = json.loads(raw_session)
        session_uuid = str(session['session_uuid'])
    except (KeyError, TypeError, json.JSONDecodeError):
        await redis_client.delete(sid_key)
        return

    online_session_key = f'{settings.TOKEN_ONLINE_REDIS_PREFIX}:session:{session_uuid}'
    await redis_client.delete(sid_key)
    await redis_client.srem(online_session_key, sid)
    if await redis_client.scard(online_session_key) == 0:
        await redis_client.delete(online_session_key)
        await redis_client.srem(settings.TOKEN_ONLINE_REDIS_PREFIX, session_uuid)
