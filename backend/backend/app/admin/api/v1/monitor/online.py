import json

from typing import Annotated

from fastapi import APIRouter, Path, Query

from backend.app.admin.schema.token import GetTokenDetail
from backend.common.enums import StatusType
from backend.common.response.response_schema import ResponseModel, ResponseSchemaModel, response_base
from backend.common.security.jwt import DependsSuperUser, jwt_decode, revoke_token
from backend.core.conf import settings
from backend.database.redis import redis_client

router = APIRouter()


async def list_user_sessions(
    *,
    user_id: int | None = None,
    username: str | None = None,
) -> list[GetTokenDetail]:
    """查询指定用户或全平台当前活跃会话列表"""
    prefix = f'{settings.TOKEN_REDIS_PREFIX}:{user_id}:*' if user_id is not None else f'{settings.TOKEN_REDIS_PREFIX}:*'
    token_keys = await redis_client.get_prefix(prefix)
    recorded_online_clients = await redis_client.smembers(settings.TOKEN_ONLINE_REDIS_PREFIX)
    online_clients = set()
    for session_uuid in recorded_online_clients:
        session_key = f'{settings.TOKEN_ONLINE_REDIS_PREFIX}:session:{session_uuid}'
        if await redis_client.scard(session_key) > 0:
            online_clients.add(session_uuid)
        else:
            await redis_client.srem(settings.TOKEN_ONLINE_REDIS_PREFIX, session_uuid)

    data: list[GetTokenDetail] = []
    for key in token_keys:
        token = await redis_client.get(key)
        if not token:
            continue
        token_payload = jwt_decode(token)
        token_user_id = token_payload.user_id
        session_uuid = token_payload.session_uuid
        token_detail = GetTokenDetail(
            id=token_user_id,
            session_uuid=session_uuid,
            username='未知',
            nickname='未知',
            ip='未知',
            os='未知',
            browser='未知',
            device='未知',
            status=StatusType.enable if session_uuid in online_clients else StatusType.disable,
            last_login_time='未知',
            expire_time=token_payload.expire_time,
        )
        raw_extra = await redis_client.get(f'{settings.TOKEN_EXTRA_INFO_REDIS_PREFIX}:{token_user_id}:{session_uuid}')
        if raw_extra:
            extra_info = json.loads(raw_extra)
            # 排除 swagger 登录生成的 token
            if extra_info.get('swagger') is not None:
                continue
            if username is not None and username != extra_info.get('username'):
                continue
            data.append(
                token_detail.model_copy(
                    update={
                        'username': extra_info.get('username', '未知'),
                        'nickname': extra_info.get('nickname', '未知'),
                        'ip': extra_info.get('ip', '未知'),
                        'os': extra_info.get('os', '未知'),
                        'browser': extra_info.get('browser', '未知'),
                        'device': extra_info.get('device', '未知'),
                        'last_login_time': extra_info.get('last_login_time', '未知'),
                    },
                ),
            )
        else:
            data.append(token_detail)
    return data


@router.get('', summary='获取在线用户', dependencies=[DependsSuperUser])
async def get_sessions(
    username: Annotated[str | None, Query(description='用户名')] = None,
) -> ResponseSchemaModel[list[GetTokenDetail]]:
    data = await list_user_sessions(username=username)
    return response_base.success(data=data)


@router.delete(
    '/{pk}',
    summary='强制下线',
    dependencies=[DependsSuperUser],
)
async def delete_session(
    pk: Annotated[int, Path(description='用户 ID')],
    session_uuid: Annotated[str, Query(description='会话 UUID')],
) -> ResponseModel:
    await revoke_token(pk, session_uuid)
    return response_base.success()
