import urllib.parse

import socketio

from backend.common.log import log
from backend.common.socketio.server import sio
from backend.core.conf import settings

_sync_manager: socketio.RedisManager | None = None


def _get_sync_manager() -> socketio.RedisManager:
    global _sync_manager
    if _sync_manager is None:
        redis_url = f'redis://:{urllib.parse.quote(settings.REDIS_PASSWORD)}@{settings.REDIS_HOST}:{settings.REDIS_PORT}/{settings.REDIS_DATABASE}'
        _sync_manager = socketio.RedisManager(redis_url, write_only=True)
    return _sync_manager


async def task_notification(user_id: int, msg: str, payload: dict | None = None) -> None:
    """
    任务通知

    :param user_id: 接收用户 ID
    :param msg: 通知信息
    :param payload: 附加任务负载
    :return:
    """
    data = {'msg': msg, **(payload or {})}
    await sio.emit('task_notification', data, to=f'user:{user_id}')


def emit_task_notification_sync(user_id: int, msg: str, payload: dict | None = None) -> None:
    """从同步 Celery Worker 发送任务通知事件"""
    try:
        data = {'msg': msg, **(payload or {})}
        _get_sync_manager().emit('task_notification', data, room=f'user:{user_id}')
    except Exception as exc:
        log.warning(f'发送 Socket.IO 同步通知失败: user_id={user_id}, error={exc}')


def notify_user_task_sync(
    db,
    *,
    user_id: int,
    title: str,
    content: str,
    msg_type: str,
    related_type: str,
    related_id: int | None = None,
    payload: dict | None = None,
) -> None:
    """持久化用户站内信并同步发送 Socket.IO task_notification"""
    try:
        from backend.app.cloudTools.model import UserMessage

        db.add(
            UserMessage(
                user_id=user_id,
                title=title,
                content=content,
                msg_type=msg_type,
                related_type=related_type,
                related_id=related_id,
            )
        )
        db.commit()
    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass
        log.warning(f'写入任务通知消息失败: user_id={user_id}, related_id={related_id}, error={exc}')

    emit_task_notification_sync(user_id, content, payload=payload)
