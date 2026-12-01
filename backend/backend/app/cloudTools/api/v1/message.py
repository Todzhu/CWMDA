"""用户站内信 API"""

from fastapi import APIRouter, Request

from backend.common.response.response_schema import ResponseModel, ResponseSchemaModel, response_base
from backend.common.security.jwt import DependsJwtAuth
from backend.common.pagination import DependsPagination, PageData
from backend.database.db import CurrentSession
from backend.app.cloudTools.crud import user_message_dao
from backend.app.cloudTools.schema import UserMessageOut, UnreadCountOut


router = APIRouter()


@router.get(
    '',
    summary='获取消息列表',
    dependencies=[DependsJwtAuth, DependsPagination],
)
async def get_messages(
    request: Request,
    db: CurrentSession,
) -> ResponseSchemaModel[PageData[UserMessageOut]]:
    """获取当前用户的消息列表"""
    user_id = request.user.id
    stmt = await user_message_dao.get_list_select(user_id=user_id)
    from backend.common.pagination import paging_data
    page = await paging_data(db, stmt)
    return response_base.success(data=page)


@router.get('/unread-count', summary='获取未读消息数', dependencies=[DependsJwtAuth])
async def get_unread_count(
    request: Request,
    db: CurrentSession,
) -> ResponseSchemaModel[UnreadCountOut]:
    """获取当前用户的未读消息数"""
    user_id = request.user.id
    count = await user_message_dao.get_unread_count(db, user_id)
    return response_base.success(data=UnreadCountOut(count=count))


@router.put('/{msg_id}/read', summary='标记消息为已读', dependencies=[DependsJwtAuth])
async def mark_as_read(
    request: Request,
    db: CurrentSession,
    msg_id: int,
) -> ResponseModel:
    """标记指定消息为已读"""
    user_id = request.user.id
    await user_message_dao.mark_as_read(db, msg_id, user_id)
    await db.commit()
    return response_base.success()


@router.put('/read-all', summary='全部标记已读', dependencies=[DependsJwtAuth])
async def mark_all_as_read(
    request: Request,
    db: CurrentSession,
) -> ResponseModel:
    """标记当前用户所有消息为已读"""
    user_id = request.user.id
    count = await user_message_dao.mark_all_as_read(db, user_id)
    await db.commit()
    return response_base.success(data={'count': count})


@router.delete('/clear', summary='清空所有消息', dependencies=[DependsJwtAuth])
async def clear_all(
    request: Request,
    db: CurrentSession,
) -> ResponseModel:
    """清空当前用户的所有消息"""
    user_id = request.user.id
    count = await user_message_dao.clear_all(db, user_id)
    await db.commit()
    return response_base.success(data={'count': count})

