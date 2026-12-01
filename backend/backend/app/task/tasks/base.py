import asyncio
import logging

from typing import Any

from celery import Task
from sqlalchemy.exc import SQLAlchemyError

from backend.core.conf import settings

logger = logging.getLogger(__name__)


class TaskBase(Task):
    """Celery 任务基类"""

    autoretry_for = (SQLAlchemyError,)
    max_retries = settings.CELERY_TASK_MAX_RETRIES

    def before_start(self, task_id: str, args, kwargs) -> None:  # noqa: ANN001
        """
        任务开始前执行钩子

        :param task_id: 任务 ID
        :return:
        """
        # 暂时禁用 async socketio 通知，避免事件循环冲突
        # await task_notification(msg=f'任务 {task_id} 开始执行')
        logger.info(f'任务 {task_id} 开始执行')

    def on_success(self, retval: Any, task_id: str, args, kwargs) -> None:  # noqa: ANN001
        """
        任务成功后执行钩子

        :param retval: 任务返回值
        :param task_id: 任务 ID
        :return:
        """
        # 暂时禁用 async socketio 通知，避免事件循环冲突
        # await task_notification(msg=f'任务 {task_id} 执行成功')
        logger.info(f'任务 {task_id} 执行成功')

    def on_failure(self, exc: Exception, task_id: str, args, kwargs, einfo) -> None:  # noqa: ANN001
        """
        任务失败后执行钩子

        :param exc: 异常对象
        :param task_id: 任务 ID
        :param einfo: 异常信息
        :return:
        """
        # 暂时禁用 async socketio 通知，避免事件循环冲突
        # asyncio.create_task(task_notification(msg=f'任务 {task_id} 执行失败'))
        logger.error(f'任务 {task_id} 执行失败: {exc}')
