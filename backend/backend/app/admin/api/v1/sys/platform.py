import psutil

from fastapi import APIRouter
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool

from backend.app.admin.schema.platform import PlatformStatusSummary
from backend.app.cloudTools.model import AnalysisTask
from backend.common.response.response_schema import ResponseSchemaModel, response_base
from backend.common.security.jwt import DependsJwtAuth
from backend.database.db import CurrentSession

router = APIRouter()


def _get_platform_load() -> tuple[float, float]:
    cpu_percent = round(psutil.cpu_percent(interval=0.1), 2)
    memory_percent = round(psutil.virtual_memory().percent, 2)
    return cpu_percent, memory_percent


def _build_status_message(level: str, active_tasks: int) -> str:
    if level == 'high':
        return '平台负载较高，任务可能需要更长时间排队'
    if level == 'busy':
        return '平台运行繁忙，任务会按提交顺序处理'
    if active_tasks > 0:
        return '平台运行正常，当前有任务正在处理'
    return '平台运行正常'


@router.get(
    '/status-summary',
    summary='获取平台运行状态摘要',
    dependencies=[DependsJwtAuth],
)
async def get_platform_status_summary(db: CurrentSession) -> ResponseSchemaModel[PlatformStatusSummary]:
    """返回普通用户可见的平台运行状态摘要，不暴露服务器监控详情。"""
    cpu_percent, memory_percent = await run_in_threadpool(_get_platform_load)

    stmt = (
        select(AnalysisTask.status, func.count(AnalysisTask.id))
        .where(AnalysisTask.status.in_(('running', 'pending')))
        .group_by(AnalysisTask.status)
    )
    result = await db.execute(stmt)
    status_counts = {status: count for status, count in result.all()}
    running_tasks = int(status_counts.get('running', 0))
    pending_tasks = int(status_counts.get('pending', 0))
    active_tasks = running_tasks + pending_tasks

    if cpu_percent >= 85 or memory_percent >= 90 or active_tasks >= 20:
        level = 'high'
    elif cpu_percent >= 65 or memory_percent >= 75 or active_tasks >= 5:
        level = 'busy'
    else:
        level = 'normal'

    data = PlatformStatusSummary(
        level=level,
        cpu_percent=cpu_percent,
        memory_percent=memory_percent,
        running_tasks=running_tasks,
        pending_tasks=pending_tasks,
        message=_build_status_message(level, active_tasks),
    )
    return response_base.success(data=data)
