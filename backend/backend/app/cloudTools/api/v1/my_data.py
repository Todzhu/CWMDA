"""我的数据 API"""

from collections.abc import AsyncGenerator
from typing import Annotated
from urllib.parse import quote

import anyio
from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse

from backend.common.response.response_schema import ResponseModel, response_base
from backend.common.security.jwt import DependsJwtAuth
from backend.database.db import CurrentSession
from backend.app.cloudTools.schema.user_file import (
    UserFileOut,
    UserFileListOut,
    UserFolderCreate,
    UserFileRename,
    UserFileMove,
    UserFileBatchDelete,
)
from backend.app.cloudTools.service.user_file_service import user_file_service


router = APIRouter()
PREVIEW_TEXT_MAX_BYTES = 256 * 1024


@router.get('/files', summary='获取文件列表', dependencies=[DependsJwtAuth])
async def get_files(
    request: Request,
    db: CurrentSession,
    parent_id: Annotated[int | None, Query(description='父文件夹ID')] = None,
    keyword: Annotated[str | None, Query(description='搜索关键词')] = None,
) -> ResponseModel:
    """获取当前用户的文件列表"""
    user_id = request.user.id
    files, total = await user_file_service.get_files(db, user_id, parent_id, keyword)
    return response_base.success(data=UserFileListOut(
        items=[UserFileOut.model_validate(f) for f in files],
        total=total,
    ))


@router.get('/storage', summary='获取存储用量', dependencies=[DependsJwtAuth])
async def get_storage(
    request: Request,
    db: CurrentSession,
) -> ResponseModel:
    """获取当前用户存储用量"""
    user_id = request.user.id
    usage = await user_file_service.get_storage_usage(db, user_id)
    return response_base.success(data=usage)


@router.get('/folders', summary='获取所有文件夹', dependencies=[DependsJwtAuth])
async def get_all_folders(
    request: Request,
    db: CurrentSession,
) -> ResponseModel:
    """获取当前用户的全部文件夹用于目录树选择"""
    user_id = request.user.id
    folders = await user_file_service.get_all_folders(db, user_id)
    return response_base.success(
        data=[UserFileOut.model_validate(folder) for folder in folders]
    )


@router.post('/folders', summary='创建文件夹', dependencies=[DependsJwtAuth])
async def create_folder(
    request: Request,
    db: CurrentSession,
    data: UserFolderCreate,
) -> ResponseModel:
    """创建文件夹"""
    user_id = request.user.id
    try:
        folder = await user_file_service.create_folder(
            db, user_id, data.name, data.parent_id
        )
        await db.commit()
        return response_base.success(data=UserFileOut.model_validate(folder))
    except ValueError as e:
        return response_base.fail(data=str(e))


@router.post('/upload', summary='上传文件', dependencies=[DependsJwtAuth])
async def upload_file(
    request: Request,
    db: CurrentSession,
    file: Annotated[UploadFile, File(description='上传的文件')],
    parent_id: Annotated[int | None, Query(description='父文件夹ID')] = None,
) -> ResponseModel:
    """上传文件"""
    user_id = request.user.id
    try:
        user_file = await user_file_service.upload_file(
            db, user_id, file, parent_id
        )
        return response_base.success(data=UserFileOut.model_validate(user_file))
    except ValueError as e:
        return response_base.fail(data=str(e))


@router.get('/download/{file_id}', summary='下载文件', dependencies=[DependsJwtAuth])
async def download_file(
    request: Request,
    db: CurrentSession,
    file_id: int,
):
    """下载文件"""
    user_id = request.user.id
    try:
        file_path, filename, mime_type = await user_file_service.get_file_for_download(
            db, user_id, file_id
        )

        async def file_iterator():
            async with await anyio.open_file(file_path, 'rb') as f:
                while chunk := await f.read(1024 * 1024):  # 1MB chunks
                    yield chunk

        return StreamingResponse(
            file_iterator(),
            media_type=mime_type or 'application/octet-stream',
            headers={
                'Content-Disposition': f'attachment; filename*=UTF-8\'\'{quote(filename)}',
                'X-Content-Type-Options': 'nosniff',
            },
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get('/{file_id}/preview', summary='预览文本或表格文件前段内容', dependencies=[DependsJwtAuth])
async def preview_file_text(
    request: Request,
    db: CurrentSession,
    file_id: int,
    max_bytes: Annotated[int, Query(ge=1024, le=PREVIEW_TEXT_MAX_BYTES)] = PREVIEW_TEXT_MAX_BYTES,
) -> ResponseModel:
    """读取用户文本/表格文件的前 max_bytes 字节用于安全预览"""
    user_id = request.user.id
    try:
        file_path, filename, mime_type = await user_file_service.get_file_for_download(
            db, user_id, file_id
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    def _read_head() -> tuple[bytes, int]:
        total = file_path.stat().st_size
        with file_path.open('rb') as handle:
            return handle.read(max_bytes), total

    chunk, total_size = await anyio.to_thread.run_sync(_read_head)
    return response_base.success(
        data={
            'filename': filename,
            'mime_type': mime_type,
            'total_size': total_size,
            'truncated': total_size > len(chunk),
            'content': chunk.decode('utf-8', errors='replace'),
        }
    )


@router.get('/example/{user_id}/{path:path}', summary='下载用户示例数据', dependencies=[DependsJwtAuth])
async def download_example_file(
    request: Request,
    user_id: int,
    path: str,
) -> StreamingResponse:
    """下载当前用户目录中的示例数据文件。"""
    if user_id != request.user.id:
        raise HTTPException(status_code=404, detail='文件不存在')
    try:
        file_path, filename, mime_type = await user_file_service.get_example_file_by_path(
            user_id, path
        )

        async def file_iterator() -> AsyncGenerator[bytes, None]:
            async with await anyio.open_file(file_path, 'rb') as f:
                while chunk := await f.read(1024 * 1024):  # 1MB chunks
                    yield chunk

        unsafe_inline = file_path.suffix.lower() in {'.htm', '.html', '.svg'}
        disposition = 'attachment' if unsafe_inline else 'inline'
        headers = {
            'Content-Disposition': f"{disposition}; filename*=UTF-8''{quote(filename)}",
            'X-Content-Type-Options': 'nosniff',
        }
        if unsafe_inline:
            headers['Content-Security-Policy'] = "sandbox; default-src 'none'"

        return StreamingResponse(
            file_iterator(),
            media_type=mime_type or 'text/plain; charset=utf-8',
            headers=headers,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail='文件不存在') from e


@router.put('/{file_id}/rename', summary='重命名', dependencies=[DependsJwtAuth])
async def rename_file(
    request: Request,
    db: CurrentSession,
    file_id: int,
    data: UserFileRename,
) -> ResponseModel:
    """重命名文件/文件夹"""
    user_id = request.user.id
    try:
        file = await user_file_service.rename(db, user_id, file_id, data.name)
        await db.commit()
        return response_base.success(data=UserFileOut.model_validate(file))
    except ValueError as e:
        return response_base.fail(data=str(e))


@router.put('/{file_id}/move', summary='移动', dependencies=[DependsJwtAuth])
async def move_file(
    request: Request,
    db: CurrentSession,
    file_id: int,
    data: UserFileMove,
) -> ResponseModel:
    """移动文件/文件夹"""
    user_id = request.user.id
    try:
        file = await user_file_service.move(
            db, user_id, file_id, data.target_parent_id
        )
        await db.commit()
        return response_base.success(data=UserFileOut.model_validate(file))
    except ValueError as e:
        return response_base.fail(data=str(e))


@router.delete('/batch', summary='批量删除', dependencies=[DependsJwtAuth])
async def batch_delete(
    request: Request,
    db: CurrentSession,
    data: UserFileBatchDelete,
) -> ResponseModel:
    """批量删除文件/文件夹"""
    user_id = request.user.id
    try:
        await user_file_service.batch_delete(db, user_id, data.ids)
        return response_base.success()
    except ValueError as e:
        return response_base.fail(data=str(e))


@router.delete('/{file_id}', summary='删除', dependencies=[DependsJwtAuth])
async def delete_file(
    request: Request,
    db: CurrentSession,
    file_id: int,
) -> ResponseModel:
    """删除文件/文件夹"""
    user_id = request.user.id
    try:
        await user_file_service.delete(db, user_id, file_id)
        return response_base.success()
    except ValueError as e:
        return response_base.fail(data=str(e))
