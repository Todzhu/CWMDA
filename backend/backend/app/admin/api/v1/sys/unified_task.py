from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query, Request

from backend.app.admin.schema.unified_task import (
    UnifiedTaskDomain,
    UnifiedTaskListResponse,
    UnifiedTaskStatus,
    UnifiedTaskStatusGroup,
    UnifiedTaskSummary,
)
from backend.app.admin.service.unified_task_service import unified_task_service
from backend.common.exception import errors
from backend.common.response.response_schema import ResponseSchemaModel, response_base
from backend.common.security.jwt import DependsJwtAuth
from backend.database.db import CurrentSession

router = APIRouter()


def _resolve_target_user_id(request: Request, scope: Literal['mine', 'all']) -> int | None:
    if scope == 'all':
        if not getattr(request.user, 'is_superuser', False):
            raise errors.ForbiddenError(msg='仅管理员可查看全部用户任务')
        return None
    return int(request.user.id)


@router.get(
    '/unified',
    summary='统一任务中心列表（聚合云工具 / 单细胞流程 / 报告生成）',
    dependencies=[DependsJwtAuth],
)
async def get_unified_tasks(
    request: Request,
    db: CurrentSession,
    domain: UnifiedTaskDomain | None = Query(default=None, description='按业务域筛选'),
    status: UnifiedTaskStatus | None = Query(default=None, description='按精确归一化状态筛选'),
    status_group: UnifiedTaskStatusGroup = Query(default='all', description='按状态分组筛选: all|active|completed|failed'),
    keyword: str | None = Query(default=None, max_length=100, description='关键词筛选'),
    active_first: bool = Query(default=False, description='是否将活跃任务置顶'),
    scope: Literal['mine', 'all'] = Query(default='mine', description='查看范围: mine(默认) | all(仅管理员)'),
    page: int = Query(default=1, ge=1, description='页码'),
    page_size: int = Query(default=20, ge=1, le=100, description='每页条数'),
) -> ResponseSchemaModel[UnifiedTaskListResponse]:
    target_user_id = _resolve_target_user_id(request, scope)
    data = await unified_task_service.list_unified_tasks(
        db,
        user_id=target_user_id,
        domain=domain,
        status=status,
        status_group=status_group,
        keyword=keyword,
        active_first=active_first,
        page=page,
        page_size=page_size,
    )
    return response_base.success(data=data)


@router.get(
    '/unified/summary',
    summary='统一任务中心实时计数摘要',
    dependencies=[DependsJwtAuth],
)
async def get_unified_task_summary(
    request: Request,
    db: CurrentSession,
    scope: Literal['mine', 'all'] = Query(default='mine', description='查看范围: mine(默认) | all(仅管理员)'),
) -> ResponseSchemaModel[UnifiedTaskSummary]:
    target_user_id = _resolve_target_user_id(request, scope)
    data = await unified_task_service.get_summary(db, user_id=target_user_id)
    return response_base.success(data=data)
