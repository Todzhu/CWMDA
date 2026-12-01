import asyncio
import json
import mimetypes
import shutil
import sys
import tempfile

from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

import anyio

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pyrate_limiter import Duration, Rate
from sqlalchemy import select

from backend.app.cloudTools.model import UserFile
from backend.app.cloudTools.schema import GetCloudToolCategories, GetCloudToolDetail
from backend.app.cloudTools.service import cloud_tool_service
from backend.common.pagination import DependsPagination, PageData
from backend.common.response.response_schema import ResponseModel, ResponseSchemaModel, response_base
from backend.common.security.jwt import DependsJwtAuth
from backend.common.storage import get_median_dir
from backend.core.conf import settings
from backend.core.path_conf import BASE_PATH, TOOLS_DIR
from backend.database.db import CurrentSession
from backend.utils.limiter import RateLimiter

router = APIRouter()
MEDIAN_DIR = get_median_dir()
PREVIEW_FILE_SUFFIXES = {'.h5ad', '.rda', '.rdata', '.rds'}


BLOCKED_TOOL_ASSET_SUFFIXES = {'.r', '.py', '.sh', '.bash', '.sif', '.img', '.yml', '.yaml', '.toml', '.env'}
ALLOWED_TOOL_PUBLIC_DIRS = {'data', 'examples', 'docs'}


def _resolve_file_under(root: Path, value: str | Path) -> Path:
    root = root.resolve()
    raw_path = Path(value)
    candidate = raw_path.resolve() if raw_path.is_absolute() else (root / raw_path).resolve()
    try:
        candidate.relative_to(root)
    except (OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail='文件路径无效') from exc
    if not candidate.is_file():
        raise HTTPException(status_code=404, detail='文件不存在')
    return candidate


def _validate_tool_public_asset_path(tools_dir: Path, actual_path: Path) -> Path:
    tools_root = tools_dir.resolve()
    resolved = actual_path.resolve()
    try:
        rel_parts = resolved.relative_to(tools_root).parts
    except ValueError as exc:
        raise HTTPException(status_code=400, detail='文件路径无效') from exc

    lower_name = resolved.name.lower()
    if (
        not rel_parts
        or any(part.startswith('.') or part == 'scripts' for part in rel_parts)
        or resolved.suffix.lower() in BLOCKED_TOOL_ASSET_SUFFIXES
        or lower_name.endswith('_tool_config.json')
        or not any(part in ALLOWED_TOOL_PUBLIC_DIRS for part in rel_parts[:-1])
    ):
        raise HTTPException(status_code=403, detail='禁止访问工具内部文件')
    return resolved


async def _resolve_user_file_url(
    db: CurrentSession,
    *,
    user_id: int,
    file_url: str,
    median_dir: Path | None = None,
    tools_dir: Path | None = None,
) -> Path:
    effective_median_dir = median_dir or MEDIAN_DIR
    effective_tools_dir = tools_dir or TOOLS_DIR
    prefix_tools = '/api/v1/sys/analysis-tools/tools/data/'
    prefix_tools_direct = '/api/v1/sys/analysis-tools/tools/'
    prefix_mydata = '/api/v1/sys/my-data/download/'
    prefix_files = '/api/v1/sys/files/'

    if file_url.startswith(prefix_tools):
        resolved = _resolve_file_under(effective_tools_dir, file_url[len(prefix_tools) :])
        return _validate_tool_public_asset_path(effective_tools_dir, resolved)
    if file_url.startswith(prefix_mydata):
        try:
            file_id = int(file_url[len(prefix_mydata) :].strip('/'))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail='文件地址无效') from exc
        stmt = select(UserFile).where(UserFile.id == file_id, UserFile.user_id == user_id)
        result = await db.execute(stmt)
        user_file = result.scalar_one_or_none()
        if not user_file or (getattr(user_file, 'type', 'file') or 'file') != 'file' or not user_file.storage_path:
            raise HTTPException(status_code=404, detail='文件不存在')
        return _resolve_file_under(effective_median_dir / str(user_id), user_file.storage_path)
    if file_url.startswith(prefix_files):
        return _resolve_file_under(BASE_PATH / 'static', file_url[len(prefix_files) :])
    if file_url.startswith(prefix_tools_direct):
        resolved = _resolve_file_under(effective_tools_dir, file_url[len(prefix_tools_direct) :])
        return _validate_tool_public_asset_path(effective_tools_dir, resolved)
    if Path(file_url).is_absolute():
        return _resolve_file_under(effective_median_dir / str(user_id) / 'temp', file_url)
    raise HTTPException(status_code=400, detail='不支持的文件地址')


async def _resolve_preview_path(db: CurrentSession, *, user_id: int, file_url: str) -> Path:
    actual_path = await _resolve_user_file_url(db, user_id=user_id, file_url=file_url)
    if actual_path.suffix.lower() not in PREVIEW_FILE_SUFFIXES:
        raise HTTPException(status_code=400, detail='不支持的预览文件类型')
    return actual_path


def _resolve_executable(configured: str, fallback: str | None = None) -> str:
    candidate = configured.strip() or (fallback or '')
    resolved = (
        str(Path(candidate).resolve()) if candidate and Path(candidate).is_absolute() else shutil.which(candidate)
    )
    if not resolved or not Path(resolved).is_file():
        raise HTTPException(status_code=503, detail='预览运行环境不可用')
    return resolved


@router.get(
    '',
    summary='获取分析工具列表',
    dependencies=[DependsJwtAuth, DependsPagination],
)
async def get_analysis_tools(
    db: CurrentSession,
    search: Annotated[str | None, Query(description='搜索关键词')] = None,
    omics: Annotated[str | None, Query(description='组学分类')] = None,
    func: Annotated[list[str] | None, Query(description='功能分类')] = None,
) -> ResponseSchemaModel[PageData[GetCloudToolDetail]]:
    """获取分析工具列表"""
    data = await cloud_tool_service.get_list(db=db, search=search, omics=omics, func=func)
    return ResponseSchemaModel[PageData[GetCloudToolDetail]](data=data)


@router.get(
    '/categories',
    summary='获取分析工具分类',
    dependencies=[DependsJwtAuth],
)
async def get_analysis_tool_categories(
    db: CurrentSession,
) -> ResponseSchemaModel[GetCloudToolCategories]:
    """获取分析工具分类"""
    data = await cloud_tool_service.get_categories(db=db)
    return ResponseSchemaModel[GetCloudToolCategories](data=data)


@router.get(
    '/{pk}',
    summary='获取分析工具详情',
    dependencies=[DependsJwtAuth],
)
async def get_analysis_tool(
    pk: int,
    db: CurrentSession,
) -> ResponseSchemaModel[GetCloudToolDetail]:
    """获取分析工具详情"""
    tool = await cloud_tool_service.get(db=db, pk=pk)
    return ResponseSchemaModel[GetCloudToolDetail](data=tool)


@router.get(
    '/tools/data/{file_path:path}',
    summary='下载工具示例数据（公开）',
)
async def download_tool_example(
    file_path: str,
) -> StreamingResponse:
    """
    下载工具示例数据文件

    路径格式: /tools/data/{完整相对路径}
    示例: /tools/data/bulk/volcano/data/volcano_example.csv
    """
    actual_path = _validate_tool_public_asset_path(
        TOOLS_DIR,
        _resolve_file_under(TOOLS_DIR, file_path),
    )

    # 获取 MIME 类型
    mime_type, _ = mimetypes.guess_type(str(actual_path))
    unsafe_inline = actual_path.suffix.lower() in {'.htm', '.html', '.svg'}
    disposition = 'attachment' if unsafe_inline else 'inline'
    headers = {
        'Content-Disposition': f"{disposition}; filename*=UTF-8''{quote(actual_path.name)}",
        'X-Content-Type-Options': 'nosniff',
    }
    if unsafe_inline:
        headers['Content-Security-Policy'] = "sandbox; default-src 'none'"

    async def file_iterator() -> AsyncGenerator[bytes, None]:
        async with await anyio.open_file(actual_path, 'rb') as f:
            while chunk := await f.read(1024 * 1024):  # 1MB chunks
                yield chunk

    return StreamingResponse(
        file_iterator(),
        media_type=mime_type or 'application/octet-stream',
        headers=headers,
    )


@router.post(
    '/tools/preview-rds',
    summary='预览当前用户可访问的 RDS/H5AD 文件元数据',
    dependencies=[DependsJwtAuth, Depends(RateLimiter(Rate(3, Duration.MINUTE)))],
)
async def preview_rds_file(
    request: Request,
    db: CurrentSession,
    request_data: dict,
) -> ResponseModel:
    """
    读取 RDS 文件并返回 metadata 摘要信息（细胞数、基因数、列信息）。
    请求体: {"file_url": "/api/v1/sys/analysis-tools/tools/data/..."}
    """
    file_url = request_data.get('file_url', '')
    if not file_url:
        return response_base.fail(data='缺少 file_url 参数')

    actual_path = await _resolve_preview_path(db, user_id=request.user.id, file_url=str(file_url))

    # 准备临时输出文件
    with tempfile.NamedTemporaryFile(suffix='.json', delete=False) as tmp:
        output_path = tmp.name

    # 根据文件扩展名选择预览脚本
    file_ext = str(actual_path).rsplit('.', 1)[-1].lower()

    if file_ext == 'h5ad':
        script_path = str(TOOLS_DIR / 'common' / 'scripts' / 'preview_h5ad.py')
        python_bin = _resolve_executable(settings.ANALYSIS_PREVIEW_PYTHON_BIN, sys.executable)
        cmd = [python_bin, script_path, '--input', str(actual_path), '--output', output_path]
    else:
        script_path = str(TOOLS_DIR / 'common' / 'scripts' / 'preview_rds.R')
        rscript_bin = _resolve_executable(settings.ANALYSIS_PREVIEW_RSCRIPT_BIN, settings.SC_QC_RSCRIPT_BIN)
        cmd = [rscript_bin, script_path, '--input', str(actual_path), '--output', output_path]

    process = None
    try:
        from backend.utils.process_env import sanitized_subprocess_env

        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=sanitized_subprocess_env(single_thread=True),
        )
        _stdout, stderr = await asyncio.wait_for(
            process.communicate(),
            timeout=settings.ANALYSIS_PREVIEW_TIMEOUT_SECONDS,
        )

        if process.returncode != 0:
            error_msg = stderr.decode('utf-8', errors='replace')[:500]
            return response_base.fail(data=f'RDS 预览失败: {error_msg}')

        # 读取结果
        result_path = anyio.Path(output_path)
        if not await result_path.is_file():
            return response_base.fail(data='预览结果文件未生成')

        async with await anyio.open_file(result_path, encoding='utf-8') as file:
            preview_data = json.loads(await file.read())

        return ResponseSchemaModel(data=preview_data)

    except asyncio.TimeoutError:
        if process and process.returncode is None:
            process.kill()
            await process.wait()
        return response_base.fail(data=f'文件预览超时（{settings.ANALYSIS_PREVIEW_TIMEOUT_SECONDS!s}s）')
    except Exception as e:
        return response_base.fail(data=f'预览出错: {e!s}')
    finally:
        # 清理临时文件
        try:
            await anyio.Path(output_path).unlink(missing_ok=True)
        except Exception:
            pass
