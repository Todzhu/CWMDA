from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from backend.app.projectInfo.schema.project_info import (
    ProjectInfoListResponse,
    ProjectInfoMainProjectResponse,
    ProjectInfoResolveResponse,
    ProjectInfoSecondLevelCodesResponse,
    ProjectInfoSyncResponse,
    ProjectInfoSyncStatus,
)
from backend.app.projectInfo.service.lims_project_service import LimsProjectService, LimsProjectServiceError
from backend.common.execution.locks import redis_lock
from backend.common.response.response_schema import ResponseSchemaModel
from backend.common.security.jwt import DependsJwtAuth, DependsSuperUser
from backend.database.db import CurrentSession

router = APIRouter(prefix='/project-info', tags=['项目信息'])


@router.get(
    '/projects',
    summary='查询 LIMS 项目信息',
    dependencies=[DependsJwtAuth],
)
async def list_project_info(
    db: CurrentSession,
    keyword: Annotated[str | None, Query(description='关键词，匹配项目编号、项目名称、客户单位、合同号')] = None,
    project_no: Annotated[str | None, Query(description='项目编号')] = None,
    project_name: Annotated[str | None, Query(description='项目名称')] = None,
    customer_company: Annotated[str | None, Query(description='客户单位')] = None,
    second_level_code: Annotated[str | None, Query(description='二级编码')] = None,
    page: Annotated[int, Query(ge=1, description='页码')] = 1,
    size: Annotated[int, Query(ge=1, le=100, description='每页数量，最大 100')] = 20,
) -> ResponseSchemaModel[ProjectInfoListResponse]:
    try:
        data = await LimsProjectService().list_cached_projects(
            db,
            keyword=keyword,
            project_no=project_no,
            project_name=project_name,
            customer_company=customer_company,
            second_level_code=second_level_code,
            page=page,
            size=size,
        )
    except LimsProjectServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return ResponseSchemaModel[ProjectInfoListResponse](data=data)


@router.get(
    '/projects/resolve',
    summary='根据数据项目编号解析 LIMS 项目信息',
    dependencies=[DependsJwtAuth],
)
async def resolve_project_info(
    db: CurrentSession,
    project_no: Annotated[str, Query(min_length=1, description='数据目录项目编号，例如 SC2510316165')],
) -> ResponseSchemaModel[ProjectInfoResolveResponse]:
    try:
        data = await LimsProjectService().resolve_cached_project(db, project_no=project_no)
    except LimsProjectServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return ResponseSchemaModel[ProjectInfoResolveResponse](data=data)


@router.get(
    '/projects/resolve-main',
    summary='合并解析 LIMS 主项目及子项目资料',
    dependencies=[DependsJwtAuth],
)
async def resolve_main_project_info(
    db: CurrentSession,
    project_no: Annotated[str, Query(min_length=2, max_length=128, description='主项目号')],
) -> ResponseSchemaModel[ProjectInfoMainProjectResponse]:
    try:
        data = await LimsProjectService().resolve_cached_main_project(db, project_no=project_no)
    except LimsProjectServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ResponseSchemaModel[ProjectInfoMainProjectResponse](data=data)


@router.get(
    '/projects/second-level-codes',
    summary='获取 LIMS 项目信息二级编码选项',
    dependencies=[DependsJwtAuth],
)
async def list_project_second_level_codes(
    db: CurrentSession,
) -> ResponseSchemaModel[ProjectInfoSecondLevelCodesResponse]:
    try:
        data = await LimsProjectService().list_second_level_codes(db)
    except LimsProjectServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return ResponseSchemaModel[ProjectInfoSecondLevelCodesResponse](data=data)


@router.post(
    '/projects/sync',
    summary='同步 LIMS 项目信息到本地缓存',
    dependencies=[DependsSuperUser],
)
async def sync_project_info(db: CurrentSession) -> ResponseSchemaModel[ProjectInfoSyncResponse]:
    lock_key = 'lims:project_info:sync:lock'
    async with redis_lock(lock_key, ttl_seconds=300) as acquired:
        if not acquired:
            raise HTTPException(status_code=409, detail='LIMS 项目信息同步正在进行中，请稍后再试')
        try:
            data = await LimsProjectService().sync_to_cache(db)
        except LimsProjectServiceError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
    return ResponseSchemaModel[ProjectInfoSyncResponse](data=data)


@router.get(
    '/projects/sync-status',
    summary='获取 LIMS 项目信息缓存同步状态',
    dependencies=[DependsJwtAuth],
)
async def get_project_info_sync_status(db: CurrentSession) -> ResponseSchemaModel[ProjectInfoSyncStatus]:
    try:
        data = await LimsProjectService().sync_status(db)
    except LimsProjectServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return ResponseSchemaModel[ProjectInfoSyncStatus](data=data)
