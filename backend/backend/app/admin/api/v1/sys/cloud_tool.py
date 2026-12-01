from pathlib import Path
from typing import Annotated
from uuid import uuid4

import anyio

from fastapi import APIRouter, Depends, File, Path as PathParam, Query, UploadFile

from backend.app.cloudTools.schema import CreateCloudToolParam, GetCloudToolDetail, UpdateCloudToolParam
from backend.app.cloudTools.service import cloud_tool_admin_service
from backend.common.exception import errors
from backend.common.pagination import DependsPagination, PageData
from backend.common.response.response_schema import ResponseModel, ResponseSchemaModel, response_base
from backend.common.security.jwt import DependsSuperUser
from backend.common.security.permission import RequestPermission
from backend.common.security.rbac import DependsRBAC
from backend.core.path_conf import TOOLS_DIR
from backend.database.db import CurrentSession, CurrentSessionTransaction
from backend.core.conf import settings
from backend.utils.file_ops import _sanitize_upload_filename

router = APIRouter()


@router.get(
    '',
    summary='获取云端工具列表',
    dependencies=[DependsSuperUser, DependsPagination],
)
async def get_cloud_tools(
    db: CurrentSession,
    search: Annotated[str | None, Query(description='搜索关键词')] = None,
    omics: Annotated[str | None, Query(description='组学分类')] = None,
    status: Annotated[int | None, Query(description='状态')] = None,
) -> ResponseSchemaModel[PageData[GetCloudToolDetail]]:
    """获取云端工具列表"""
    data = await cloud_tool_admin_service.get_list(db=db, search=search, omics=omics, status=status)
    return ResponseSchemaModel[PageData[GetCloudToolDetail]](data=data)


@router.get(
    '/{pk}',
    summary='获取云端工具详情',
    dependencies=[DependsSuperUser],
)
async def get_cloud_tool(
    db: CurrentSession,
    pk: Annotated[int, PathParam(description='工具 ID')],
) -> ResponseSchemaModel[GetCloudToolDetail]:
    """获取云端工具详情"""
    tool = await cloud_tool_admin_service.get(db=db, pk=pk)
    return ResponseSchemaModel[GetCloudToolDetail](data=tool)


@router.post(
    '/example-upload',
    summary='上传工具示例文件',
    dependencies=[
        Depends(RequestPermission('sys:cloud-tool:edit')),
        DependsRBAC,
    ],
)
async def upload_tool_example(
    file: Annotated[UploadFile, File(description='工具示例文件')],
) -> ResponseModel:
    """上传工具示例文件并保存到 TOOLS_DIR/examples"""
    stem, extension = _sanitize_upload_filename(file.filename)
    if extension not in {'csv', 'txt', 'xlsx', 'xls', 'tsv', 'rds', 'h5ad', 'rda'}:
        raise errors.RequestError(msg='不支持的示例数据格式')
    max_size = settings.UPLOAD_FILE_SIZE_MAX
    if file.size is not None and file.size > max_size:
        raise errors.PayloadTooLargeError(msg='示例文件超过大小限制')
    safe_name = f'{stem}.{extension}'
    saved_name = f'{uuid4().hex[:12]}_{safe_name}'
    examples_dir = (TOOLS_DIR / 'examples').resolve()
    examples_dir.mkdir(parents=True, exist_ok=True)
    target_path = (examples_dir / saved_name).resolve()
    if not target_path.is_relative_to(examples_dir):
        raise errors.RequestError(msg='无效的文件路径')

    written = 0
    try:
        async with await anyio.open_file(target_path, 'wb') as out_file:
            while chunk := await file.read(1024 * 1024):
                written += len(chunk)
                if written > max_size:
                    raise errors.PayloadTooLargeError(msg=f'文件大小超过限制（最大 {max_size} 字节）')
                await out_file.write(chunk)
    except BaseException:
        target_path.unlink(missing_ok=True)
        raise

    return response_base.success(
        data={
            'url': f'/api/v1/sys/analysis-tools/tools/data/examples/{saved_name}',
            'filename': safe_name,
            'size': written,
        }
    )


@router.post(
    '',
    summary='创建云端工具',
    dependencies=[
        Depends(RequestPermission('sys:cloud-tool:add')),
        DependsRBAC,
    ],
)
async def create_cloud_tool(
    db: CurrentSessionTransaction,
    obj: CreateCloudToolParam,
) -> ResponseModel:
    """创建云端工具"""
    await cloud_tool_admin_service.create(db=db, obj=obj)
    return response_base.success()


@router.put(
    '/{pk}',
    summary='更新云端工具',
    dependencies=[
        Depends(RequestPermission('sys:cloud-tool:edit')),
        DependsRBAC,
    ],
)
async def update_cloud_tool(
    db: CurrentSessionTransaction,
    pk: Annotated[int, PathParam(description='工具 ID')],
    obj: UpdateCloudToolParam,
) -> ResponseModel:
    """更新云端工具"""
    await cloud_tool_admin_service.update(db=db, pk=pk, obj=obj)
    return response_base.success()


@router.delete(
    '/{pk}',
    summary='删除云端工具',
    dependencies=[
        Depends(RequestPermission('sys:cloud-tool:del')),
        DependsRBAC,
    ],
)
async def delete_cloud_tool(
    db: CurrentSessionTransaction,
    pk: Annotated[int, PathParam(description='工具 ID')],
) -> ResponseModel:
    """删除云端工具"""
    count = await cloud_tool_admin_service.delete(db=db, pk=pk)
    if count > 0:
        return response_base.success()
    return response_base.fail()
