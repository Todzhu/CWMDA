"""
分析任务执行 API
"""
import asyncio
import mimetypes
import os
import re
import shutil
import uuid
import zipfile
from datetime import timedelta
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

import anyio
from fastapi import APIRouter, File, HTTPException, Path as PathParam, Query, Request, UploadFile
from fastapi.responses import FileResponse

from sqlalchemy import func, select, update

from backend.app.cloudTools.crud import cloud_tool_dao
from backend.app.cloudTools.crud.crud_user_file import user_file_dao
from backend.app.cloudTools.api.v1.cloud_tool import (
    _resolve_file_under,
    _resolve_preview_path,
    _resolve_user_file_url,
)
from backend.app.cloudTools.model import AnalysisTask, UserFile
from backend.app.cloudTools.schema.analysis_task import (
    ExecuteToolRequest,
    ExecuteToolResponse,
    SaveTaskFilesToMyDataRequest,
    TaskListResponse,
    TaskStatusResponse,
)
from backend.app.cloudTools.service.analysis_task_service import ACTIVE_STATUSES, _utc_now_naive, analysis_task_service
from backend.app.cloudTools.service.user_file_service import UserFileService, user_file_service
from backend.app.cloudTools.service.tool_arguments import validate_input_files, validate_tool_arguments
from backend.app.cloudTools.service.knockout_preflight import check_knockout_input, is_knockout_tool
from backend.app.task.tasks.r_script_runner import run_r_script
from backend.common.exception import errors
from backend.common.response.response_schema import ResponseModel, ResponseSchemaModel, response_base
from backend.common.security.jwt import DependsJwtAuth
from backend.common.storage import get_median_dir
from backend.core.conf import settings
from backend.core.path_conf import TOOLS_DIR
from backend.database.db import CurrentSession
from backend.utils.timezone import timezone

# 用户文件存储根目录（与 user_file_service 保持一致）
MEDIAN_DIR = get_median_dir()

router = APIRouter()


def _directory_size(root: Path) -> int:
    if not root.exists():
        return 0
    root_resolved = root.resolve()
    total = 0
    for path in root.rglob('*'):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            path.resolve().relative_to(root_resolved)
        except ValueError:
            continue
        total += path.stat().st_size
    return total


def _validate_inline_file_contents(file_contents: dict[str, str]) -> None:
    total_size = sum(len(content.encode()) for content in file_contents.values())
    if total_size > settings.ANALYSIS_INLINE_CONTENT_SIZE_MAX:
        raise errors.PayloadTooLargeError(
            msg=f'内联文件内容超过限制（最大 {settings.ANALYSIS_INLINE_CONTENT_SIZE_MAX} 字节）'
        )
    for key in file_contents:
        if '..' in key or not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}', key):
            raise errors.RequestError(msg='文件参数名称不合法')


def _safe_resolve_file_under(root: Path, value: str | Path) -> Path | None:
    try:
        return _resolve_file_under(root, value)
    except HTTPException:
        return None


def _write_inline_files(output_dir: Path, file_contents: dict[str, str]) -> dict[str, str]:
    written: dict[str, str] = {}
    for key, content in file_contents.items():
        if content:
            file_path = output_dir / f'{key}.csv'
            file_path.write_text(content, encoding='utf-8')
            written[key] = str(file_path)
    return written


@router.post('/upload-temp', summary='上传临时分析文件', dependencies=[DependsJwtAuth])
async def upload_temp_file(
    request: Request,
    file: Annotated[UploadFile, File(description='上传的文件')],
) -> ResponseModel:
    """上传文件到临时目录（用于分析工具，不进入用户文件列表）"""
    user_id = request.user.id
    temp_dir = MEDIAN_DIR / str(user_id) / 'temp'
    temp_dir.mkdir(parents=True, exist_ok=True)

    used = await anyio.to_thread.run_sync(_directory_size, temp_dir)
    quota_remaining = max(settings.USER_TEMP_STORAGE_QUOTA_BYTES - used, 0)
    UserFileService._validate_declared_upload_size(file, quota_remaining=quota_remaining)

    # UUID 命名，保留原始扩展名
    ext = Path(file.filename or '').suffix
    temp_name = f"{uuid.uuid4().hex}{ext}"
    file_path = temp_dir / temp_name

    try:
        await UserFileService._write_upload_file(
            file,
            file_path,
            max_size=settings.UPLOAD_FILE_SIZE_MAX,
            quota_remaining=quota_remaining,
        )
    except ValueError as exc:
        raise errors.RequestError(msg=str(exc)) from exc

    created_at = timezone.now()
    expires_at = created_at + timedelta(seconds=settings.TEMP_FILE_TTL_SECONDS)

    return response_base.success(data={
        'temp_path': str(file_path),
        'original_name': file.filename,
        'created_at': timezone.to_str(created_at),
        'expires_at': timezone.to_str(expires_at),
    })


async def _check_knockout_submission(db, request: Request, tool, body: ExecuteToolRequest) -> dict:
    # Resolve every file through the same ownership boundary as the existing preview.
    file_url = body.file_urls.get('input')
    if not file_url and body.files.get('input'):
        file_url = f"/api/v1/sys/my-data/download/{body.files['input']}"
    if not file_url or body.file_contents.get('input'):
        raise errors.RequestError(msg='请选择 Seurat RDS/H5AD 文件后再检查')
    path = await _resolve_preview_path(db, user_id=request.user.id, file_url=file_url)
    return await check_knockout_input(tool, path, body.params, user_id=request.user.id)


@router.post('/{tool_id}/preflight', summary='检查目标基因在所选细胞中的表达量', dependencies=[DependsJwtAuth])
async def preflight_tool(db: CurrentSession, request: Request, tool_id: int, body: ExecuteToolRequest) -> ResponseModel:
    tool = await cloud_tool_dao.get(db, tool_id)
    if not tool:
        raise errors.NotFoundError(msg='工具不存在')
    if tool.status != 1:
        raise errors.ForbiddenError(msg='该工具已停用')
    if not is_knockout_tool(tool):
        raise errors.RequestError(msg='该工具不支持目标基因表达预检查')
    _validate_inline_file_contents(body.file_contents)
    try:
        validate_tool_arguments(tool, {**body.files, **body.file_urls}, body.params)
    except ValueError as exc:
        raise errors.RequestError(msg=str(exc)) from exc
    return response_base.success(data=await _check_knockout_submission(db, request, tool, body))


@router.post(
    '/{tool_id}/execute',
    summary='执行分析工具',
    dependencies=[DependsJwtAuth],
)
async def execute_tool(
    db: CurrentSession,
    request: Request,
    tool_id: Annotated[int, PathParam(description='工具ID')],
    body: ExecuteToolRequest,
) -> ResponseSchemaModel[ExecuteToolResponse]:
    """提交分析任务"""
    # 验证工具存在
    tool = await cloud_tool_dao.get(db, tool_id)
    if not tool:
        raise errors.NotFoundError(msg='工具不存在')
    if tool.status != 1:
        raise errors.ForbiddenError(msg='该工具已停用，暂不能提交任务')
    
    user_id = request.user.id
    _validate_inline_file_contents(body.file_contents)
    try:
        validate_tool_arguments(tool, {**body.files, **body.file_urls, **body.file_contents}, body.params)
    except ValueError as exc:
        raise errors.RequestError(msg=str(exc)) from exc
    if is_knockout_tool(tool):
        preflight = await _check_knockout_submission(db, request, tool, body)
        if not preflight['passed']:
            raise errors.RequestError(msg=preflight['message'], data={'preflight': preflight})
    submission_fingerprint = analysis_task_service.build_fingerprint(tool_id=tool_id, request_data=body)
    
    # 创建任务目录
    task_uuid = str(uuid.uuid4())
    output_dir = MEDIAN_DIR / str(user_id) / 'tasks' / task_uuid
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # 处理输入文件
    input_files = {}
    user_root = MEDIAN_DIR / str(user_id)
    
    # 1. 处理直接提交的文件内容（表格数据）
    try:
        input_files.update(
            await anyio.to_thread.run_sync(_write_inline_files, output_dir, body.file_contents)
        )
    except Exception:
        await _remove_output_dir(str(output_dir))
        raise

    # 2. 处理文件 URL（示例数据等二进制文件）
    try:
        for key, url in body.file_urls.items():
            if url and key not in input_files:
                file_path = await _resolve_user_file_url(
                    db,
                    user_id=user_id,
                    file_url=url,
                    median_dir=MEDIAN_DIR,
                    tools_dir=TOOLS_DIR,
                )
                input_files[key] = str(file_path)
    except Exception:
        await _remove_output_dir(str(output_dir))
        raise

    # 3. 处理引用的已上传文件（如果有）
    for key, file_id in body.files.items():
        if file_id and key not in input_files:  # 优先使用 file_contents 和 file_urls
            stmt = select(UserFile).where(UserFile.id == file_id, UserFile.user_id == user_id)
            result = await db.execute(stmt)
            user_file = result.scalar_one_or_none()
            if user_file and user_file.storage_path:
                file_path = _safe_resolve_file_under(user_root, user_file.storage_path)
                if file_path:
                    input_files[key] = str(file_path)

    # Check the resolved filenames before recording or queueing the task.
    edited_tables = set(body.file_contents)
    edited_tables.update(key for key, path in input_files.items() if Path(path).parent == user_root / 'temp')
    try:
        validate_input_files(tool.input_schema, input_files, edited_tables=edited_tables)
    except ValueError as exc:
        await _remove_output_dir(str(output_dir))
        raise errors.RequestError(msg=str(exc)) from exc

    # 生成任务名称：用户自定义 > 默认格式
    task_name = body.task_name
    if not task_name:
        # 默认格式：工具名称_任务ID后6位（ID 还没生成，先用 uuid 后6位）
        task_name = f"{tool.title}_{task_uuid[-6:]}"

    # 创建任务记录
    task = AnalysisTask(
        user_id=user_id,
        tool_id=tool_id,
        status='pending',
        task_name=task_name,
        tool_name=tool.title,
        input_params=body.params,
        input_files=input_files,
        submission_fingerprint=submission_fingerprint,
        output_dir=str(output_dir),
    )
    try:
        await analysis_task_service.create_guarded(
            db,
            task,
            fingerprint=submission_fingerprint,
        )
    except Exception:
        await _remove_output_dir(str(output_dir))
        raise

    # 发送 Celery 任务并保存 task_id
    try:
        celery_result = run_r_script.delay(task.id)
    except Exception as exc:
        await db.execute(
            update(AnalysisTask)
            .where(AnalysisTask.id == task.id, AnalysisTask.status == 'pending')
            .values(status='failed', error_message='任务提交失败', completed_at=_utc_now_naive())
        )
        await db.commit()
        await _remove_output_dir(str(output_dir))
        raise errors.ServerError(msg='任务提交失败，请稍后重试') from exc
    await db.execute(
        update(AnalysisTask)
        .where(AnalysisTask.id == task.id)
        .values(celery_task_id=celery_result.id)
    )
    await db.commit()
    
    return ResponseSchemaModel[ExecuteToolResponse](
        data=ExecuteToolResponse(
            task_id=task.id,
            status='pending',
            message='任务已提交',
            is_long_running=tool.is_long_running or False
        )
    )


@router.get(
    '/tasks',
    summary='查询任务列表',
    dependencies=[DependsJwtAuth],
)
async def get_task_list(
    db: CurrentSession,
    request: Request,
    status: Annotated[str | None, Query(description='状态筛选')] = None,
    page: Annotated[int, Query(ge=1, description='页码')] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description='每页数量')] = 20,
) -> ResponseSchemaModel[TaskListResponse]:
    """查询用户的分析任务列表"""
    user_id = request.user.id
    
    # 构建查询
    stmt = select(AnalysisTask).where(AnalysisTask.user_id == user_id)
    count_stmt = select(func.count()).select_from(AnalysisTask).where(AnalysisTask.user_id == user_id)
    
    # 状态筛选
    if status:
        stmt = stmt.where(AnalysisTask.status == status)
        count_stmt = count_stmt.where(AnalysisTask.status == status)
    
    # 排序：最新在前
    stmt = stmt.order_by(AnalysisTask.created_at.desc())
    
    # 分页
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    
    # 执行查询
    result = await db.execute(stmt)
    tasks = result.scalars().all()
    
    count_result = await db.execute(count_stmt)
    total = count_result.scalar() or 0
    
    return ResponseSchemaModel[TaskListResponse](
        data=TaskListResponse(
            items=[TaskStatusResponse.model_validate(t) for t in tasks],
            total=total,
            page=page,
            page_size=page_size
        )
    )


@router.get(
    '/tasks/summary',
    summary='获取当前用户任务概览统计',
    dependencies=[DependsJwtAuth],
)
async def get_task_summary(
    db: CurrentSession,
    request: Request,
    recent_limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> ResponseModel:
    """单次聚合查询返回任务各状态数量及最近任务列表"""
    user_id = request.user.id
    counts_stmt = (
        select(AnalysisTask.status, func.count())
        .where(AnalysisTask.user_id == user_id)
        .group_by(AnalysisTask.status)
    )
    counts_rows = (await db.execute(counts_stmt)).all()
    counts_map = {str(status): int(cnt) for status, cnt in counts_rows}
    recent_stmt = (
        select(AnalysisTask)
        .where(AnalysisTask.user_id == user_id)
        .order_by(AnalysisTask.created_at.desc())
        .limit(recent_limit)
    )
    recent_tasks = (await db.execute(recent_stmt)).scalars().all()
    total = sum(counts_map.values())
    return response_base.success(
        data={
            'total': total,
            'pending': counts_map.get('pending', 0),
            'running': counts_map.get('running', 0),
            'completed': counts_map.get('completed', 0),
            'failed': counts_map.get('failed', 0),
            'cancelling': counts_map.get('cancelling', 0),
            'cancelled': counts_map.get('cancelled', 0),
            'recent_tasks': [TaskStatusResponse.model_validate(t) for t in recent_tasks],
        }
    )


async def _get_user_task(
    db: CurrentSession,
    task_id: int,
    user_id: int,
    *,
    for_update: bool = False,
) -> AnalysisTask:
    stmt = select(AnalysisTask).where(
        AnalysisTask.id == task_id,
        AnalysisTask.user_id == user_id,
    )
    if for_update:
        stmt = stmt.with_for_update()
    result = await db.execute(stmt)
    task = result.scalar_one_or_none()
    if not task:
        raise errors.NotFoundError(msg='任务不存在')
    return task


async def _remove_output_dir(output_dir: str) -> None:
    await anyio.to_thread.run_sync(lambda: shutil.rmtree(output_dir, ignore_errors=True))


@router.get(
    '/tasks/{task_id}',
    summary='查询任务状态',
    dependencies=[DependsJwtAuth],
)
async def get_task_status(
    db: CurrentSession,
    request: Request,
    task_id: Annotated[int, PathParam(description='任务ID')],
) -> ResponseSchemaModel[TaskStatusResponse]:
    """查询分析任务状态"""
    task = await _get_user_task(db, task_id, request.user.id)
    return ResponseSchemaModel[TaskStatusResponse](data=task)


def _get_file_category(suffix: str) -> str:
    """根据后缀判断文件类别"""
    s = suffix.lower()
    if s in ('.png', '.jpg', '.jpeg', '.svg'):
        return 'image'
    if s in ('.csv', '.tsv', '.txt'):
        return 'table'
    if s == '.pdf':
        return 'pdf'
    return 'binary'


def _scan_task_files(output_path: Path) -> list[dict]:
    if not output_path.exists():
        return []
    output_root = output_path.resolve()
    files = []
    excluded_names = {'run.log', 'run_manifest.json', '.execution.lock'}
    for f in sorted(output_root.rglob('*')):
        if f.is_symlink() or not f.is_file() or f.name in excluded_names:
            continue
        try:
            rel = f.resolve().relative_to(output_root)
        except ValueError:
            continue
        if any(part.startswith('.') for part in rel.parts):
            continue
        files.append({
            'name': rel.as_posix(),
            'size': f.stat().st_size,
            'type': _get_file_category(f.suffix),
        })
    return files


@router.get(
    '/tasks/{task_id}/result-files',
    summary='获取任务结果文件列表',
    dependencies=[DependsJwtAuth],
)
async def list_task_files(
    db: CurrentSession,
    request: Request,
    task_id: Annotated[int, PathParam(description='任务ID')],
):
    """列出任务输出目录下的所有文件"""
    task = await _get_user_task(db, task_id, request.user.id)

    files = (
        await anyio.to_thread.run_sync(_scan_task_files, Path(task.output_dir))
        if task.output_dir
        else []
    )
    return response_base.success(data=files)


@router.get(
    '/tasks/{task_id}/files/{file_path:path}',
    summary='获取任务结果文件',
    dependencies=[DependsJwtAuth],
)
async def get_task_file(
    db: CurrentSession,
    request: Request,
    task_id: Annotated[int, PathParam(description='任务ID')],
    file_path: str,
) -> FileResponse:
    """获取任务输出文件"""
    task = await _get_user_task(db, task_id, request.user.id)
    if not task.output_dir:
        raise errors.NotFoundError(msg='文件不存在')

    output_root = Path(task.output_dir).resolve()
    full_path = (output_root / file_path).resolve()

    try:
        full_path.relative_to(output_root)
    except ValueError as exc:
        raise errors.ForbiddenError(msg='无权访问该文件') from exc

    if not full_path.exists() or not full_path.is_file():
        raise errors.NotFoundError(msg='文件不存在')

    unsafe_inline = full_path.suffix.lower() in {'.htm', '.html', '.svg'}
    disposition = 'attachment' if unsafe_inline else 'inline'
    headers = {
        'Content-Disposition': f"{disposition}; filename*=UTF-8''{quote(full_path.name)}",
        'X-Content-Type-Options': 'nosniff',
    }
    if unsafe_inline:
        headers['Content-Security-Policy'] = "sandbox; default-src 'none'"

    return FileResponse(
        path=str(full_path),
        filename=full_path.name,
        headers=headers,
    )


_TASK_ZIP_LOCKS: dict[int, asyncio.Lock] = {}


def _safe_task_zip_filename(task: AnalysisTask) -> str:
    raw = (task.task_name or f'task_{task.id}').strip()
    safe = ''.join('_' if ch in '\\/:*?"<>|\t\r\n' else ch for ch in raw).strip('._ ')
    return f'{safe or f"task_{task.id}"}.zip'


def _ensure_task_results_zip(output_root: Path, task_id: int) -> Path:
    files = _scan_task_files(output_root)
    if not files:
        raise errors.NotFoundError(msg='没有可下载的结果文件')
    entries: list[tuple[Path, str]] = []
    latest_mtime = 0.0
    for item in files:
        rel_name = item['name']
        resolved = _resolve_file_under(output_root, rel_name)
        latest_mtime = max(latest_mtime, resolved.stat().st_mtime)
        entries.append((resolved, rel_name))

    downloads_dir = output_root / '.downloads'
    downloads_dir.mkdir(parents=True, exist_ok=True)
    zip_path = downloads_dir / f'task_{task_id}_results.zip'
    if zip_path.is_file() and zip_path.stat().st_mtime >= latest_mtime:
        try:
            with zipfile.ZipFile(zip_path, 'r') as existing:
                if set(existing.namelist()) == {rel for _, rel in entries}:
                    return zip_path
        except zipfile.BadZipFile:
            pass

    temp_path = downloads_dir / f'.task_{task_id}_{os.getpid()}_{uuid.uuid4().hex[:8]}.zip.tmp'
    try:
        with zipfile.ZipFile(temp_path, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
            for file_path, rel_name in entries:
                archive.write(file_path, rel_name)
        temp_path.replace(zip_path)
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise
    return zip_path


@router.get(
    '/tasks/{task_id}/download-all',
    summary='打包下载任务全部结果文件',
    dependencies=[DependsJwtAuth],
)
async def download_all_task_files(
    db: CurrentSession,
    request: Request,
    task_id: Annotated[int, PathParam(description='任务ID')],
) -> FileResponse:
    """将任务输出目录下的非内部结果文件打包为 ZIP 下载"""
    task = await _get_user_task(db, task_id, request.user.id)
    if not task.output_dir:
        raise errors.NotFoundError(msg='没有可下载的结果文件')
    output_root = Path(task.output_dir).resolve()
    if not output_root.exists():
        raise errors.NotFoundError(msg='没有可下载的结果文件')

    lock = _TASK_ZIP_LOCKS.setdefault(task.id, asyncio.Lock())
    async with lock:
        zip_path = await anyio.to_thread.run_sync(_ensure_task_results_zip, output_root, task.id)

    filename = _safe_task_zip_filename(task)
    return FileResponse(
        path=str(zip_path),
        filename=filename,
        media_type='application/zip',
        headers={
            'Content-Disposition': f"attachment; filename*=UTF-8''{quote(filename)}",
            'Cache-Control': 'private, no-store',
            'X-Content-Type-Options': 'nosniff',
        },
    )


@router.post(
    '/tasks/{task_id}/cancel',
    summary='取消分析任务',
    dependencies=[DependsJwtAuth],
)
async def cancel_task(
    db: CurrentSession,
    request: Request,
    task_id: Annotated[int, PathParam(description='任务ID')],
) -> ResponseModel:
    """取消等待中或运行中的分析任务"""
    task = await _get_user_task(db, task_id, request.user.id, for_update=True)
    if task.status in ('cancelling', 'cancelled'):
        return response_base.success(data={'id': task.id, 'status': task.status})
    if task.status not in ('pending', 'running'):
        raise errors.ConflictError(msg='当前状态的任务不能取消')

    if task.status == 'pending':
        task.status = 'cancelled'
        task.completed_at = _utc_now_naive()
    else:
        task.status = 'cancelling'
    task.error_message = '任务已由用户取消'
    await db.commit()
    return response_base.success(data={'id': task.id, 'status': task.status})


@router.post(
    '/tasks/{task_id}/save-to-mydata',
    summary='保存分析结果到我的数据',
    dependencies=[DependsJwtAuth],
)
async def save_task_files_to_mydata(
    db: CurrentSession,
    request: Request,
    task_id: Annotated[int, PathParam(description='任务ID')],
    body: SaveTaskFilesToMyDataRequest,
) -> ResponseModel:
    """将分析任务结果文件保存到当前用户的我的数据目录"""
    user_id = request.user.id
    task = await _get_user_task(db, task_id, user_id)
    if task.status != 'completed':
        raise errors.ConflictError(msg='仅支持保存已完成任务的结果文件')
    if not task.output_dir:
        raise errors.NotFoundError(msg='任务输出目录不存在')

    output_root = Path(task.output_dir).resolve()
    available_files = await anyio.to_thread.run_sync(_scan_task_files, output_root)
    if not available_files:
        raise errors.NotFoundError(msg='没有可保存的结果文件')

    available_map = {item['name']: item for item in available_files}
    if body.file_names:
        selected_names: list[str] = []
        seen: set[str] = set()
        for rel_name in body.file_names:
            cleaned = rel_name.strip().lstrip('/')
            if cleaned not in available_map:
                raise errors.RequestError(msg=f'结果文件不存在: {rel_name}')
            if cleaned not in seen:
                seen.add(cleaned)
                selected_names.append(cleaned)
    else:
        selected_names = [item['name'] for item in available_files]

    source_files: list[tuple[str, Path, int]] = []
    for rel_name in selected_names:
        resolved = _resolve_file_under(output_root, rel_name)
        size = int(available_map[rel_name]['size'])
        source_files.append((rel_name, resolved, size))

    try:
        result = await user_file_service.save_directory_files_to_mydata(
            db,
            user_id,
            source_files,
            body.folder_name or task.task_name or f'task_{task.id}',
            body.parent_id,
        )
    except ValueError as exc:
        raise errors.RequestError(msg=str(exc)) from exc
    return response_base.success(data=result)


@router.get(
    '/tasks/{task_id}/input-data',
    summary='获取任务输入数据',
    dependencies=[DependsJwtAuth],
)
async def get_task_input_data(
    db: CurrentSession,
    request: Request,
    task_id: Annotated[int, PathParam(description='任务ID')],
) -> ResponseSchemaModel[dict]:
    """获取任务输入文件的 CSV 内容，用于前端回填"""
    task = await _get_user_task(db, task_id, request.user.id)
    file_contents = await anyio.to_thread.run_sync(_read_input_csv_files, task.input_files or {})

    return ResponseSchemaModel(data={
        'file_contents': file_contents,
        'input_params': task.input_params or {},
    })


def _read_input_csv_files(input_files: dict[str, str]) -> dict[str, str]:
    file_contents = {}
    remaining = settings.ANALYSIS_INLINE_CONTENT_SIZE_MAX
    for key, file_path in input_files.items():
        path = Path(file_path)
        if path.suffix.lower() != '.csv':
            continue
        try:
            with path.open('rb') as file:
                content = file.read(remaining + 1)
            if len(content) > remaining:
                raise errors.PayloadTooLargeError(msg='输入文件过大，无法回填表格，请通过文件选择器重新选择原始文件')
            remaining -= len(content)
            file_contents[key] = content.decode('utf-8')
        except (OSError, UnicodeError):
            continue
    return file_contents


@router.delete(
    '/tasks/batch',
    summary='批量删除任务',
    dependencies=[DependsJwtAuth],
)
async def delete_tasks_batch(
    db: CurrentSession,
    request: Request,
    ids: Annotated[list[int], Query(description='任务ID列表')],
) -> ResponseModel:
    """批量删除分析任务"""
    user_id = request.user.id

    stmt = select(AnalysisTask).where(
        AnalysisTask.id.in_(ids),
        AnalysisTask.user_id == user_id,
    ).with_for_update()
    result = await db.execute(stmt)
    tasks_to_delete = result.scalars().all()

    if any(task.status in ACTIVE_STATUSES for task in tasks_to_delete):
        raise errors.ConflictError(msg='包含尚未结束的任务，请等待任务结束后再删除')
    output_dirs = [task.output_dir for task in tasks_to_delete if task.output_dir]
    for task in tasks_to_delete:
        await db.delete(task)

    await db.commit()
    for output_dir in output_dirs:
        await _remove_output_dir(output_dir)

    return ResponseModel(msg=f'成功删除 {len(tasks_to_delete)} 个任务')


@router.delete(
    '/tasks/{task_id}',
    summary='删除任务',
    dependencies=[DependsJwtAuth],
)
async def delete_task(
    db: CurrentSession,
    request: Request,
    task_id: Annotated[int, PathParam(description='任务ID')],
) -> ResponseModel:
    """删除分析任务"""
    task = await _get_user_task(db, task_id, request.user.id, for_update=True)

    if task.status in ACTIVE_STATUSES:
        raise errors.ConflictError(msg='任务尚未结束，请等待任务结束后再删除')
    output_dir = task.output_dir
    await db.delete(task)
    await db.commit()
    if output_dir:
        await _remove_output_dir(output_dir)

    return ResponseModel(msg='删除成功')


@router.put(
    '/tasks/{task_id}',
    summary='更新任务信息',
    dependencies=[DependsJwtAuth],
)
async def update_task(
    db: CurrentSession,
    request: Request,
    task_id: Annotated[int, PathParam(description='任务ID')],
    task_name: Annotated[str | None, Query(description='任务名称', max_length=128)] = None,
) -> ResponseModel:
    """更新任务信息（如任务名称）"""
    task = await _get_user_task(db, task_id, request.user.id)
    if task_name is not None:
        task.task_name = task_name

    await db.commit()
    return ResponseModel(msg='更新成功')
