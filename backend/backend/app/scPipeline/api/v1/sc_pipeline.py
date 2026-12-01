import asyncio
from datetime import datetime
import hashlib
import json
import mimetypes
from pathlib import Path
import secrets
from typing import Annotated, Literal
from urllib.parse import quote
import zipfile
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Path as PathParam, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field, ValidationError

from backend.common.log import log
from backend.common.response.response_schema import ResponseModel, response_base
from backend.common.security.jwt import DependsJwtAuth
from backend.database.redis import redis_client
from backend.database.db import CurrentSession, async_db_session
from backend.app.cloudTools.service.user_file_service import user_file_service
from backend.app.scPipeline.crud import sc_pipeline_crud
from backend.app.scPipeline.schema import (
    ScPipelineCreate, ScPipelineUpdate, ScPipelineResponse,
    ScPipelineListResponse, StepRunRequest, StepResponse,
)
from backend.app.scPipeline.service import (
    ScanpyPipelineRunner,
    ScPipelineRunnerError,
    cleanup_pipeline_output,
    source_project_service,
)
from backend.app.scPipeline.service.annotation import list_celltypist_models
from backend.app.scPipeline.service.io import validate_pipeline_sample_names
from backend.app.scPipeline.schema.step_params import PARAM_ALIASES, PARAM_MODELS, validate_step_params
from backend.app.scPipeline.service.execution_state import ACTIVE_STATUSES, published_statement
from backend.app.scPipeline.service.output_manifest import (
    checked_output_path, execution_lock, output_files, output_version_root, pipeline_output_root,
)
from backend.app.task.tasks.sc_pipeline_runner import run_sc_pipeline_step

router = APIRouter(prefix='/sc-pipeline', tags=['单细胞分析流程'])

EXCLUDED_DOWNLOAD_SUFFIXES = {'.h5ad', '.json', '.log', '.rmd'}
ROOT_DOWNLOAD_FILES = (
    (Path('result.rds'), 'result.rds'),
)
REPORT_DOWNLOAD_FILES = (
    (Path('report.html'), '结题报告/report.html'),
)
DOWNLOAD_ANALYSIS_ROOT = '分析结果'
EXCLUDED_DOWNLOAD_ROOT_NAMES = {'.downloads', '.history'}
EXCLUDED_DOWNLOAD_RELATIVE_PATHS = {Path('result.rds'), Path('report.html')}
EXCLUDED_FILE_BROWSER_NAMES = {'step_manifest.json'}
DOWNLOAD_TICKET_TTL_SECONDS = 30 * 60
DOWNLOAD_TICKET_REDIS_PREFIX = 'fba:sc-pipeline:download-ticket'


class PipelineFileDownloadRequest(BaseModel):
    file_path: str
    version: str | None = Field(default=None, max_length=50, pattern=r'^[A-Za-z0-9_-]+$')


class SavePipelineToMyDataRequest(BaseModel):
    file_paths: list[str] | None = None
    folder_name: str | None = Field(default=None, max_length=255)
    parent_id: int | None = None


def _download_ticket_key(token: str) -> str:
    return f'{DOWNLOAD_TICKET_REDIS_PREFIX}:{hashlib.sha256(token.encode()).hexdigest()}'


async def _create_download_ticket(*, pipeline_id: int, user_id: int, file_path: str, kind: str = 'file', version: str | None = None) -> str:
    token = secrets.token_urlsafe(32)
    await redis_client.setex(
        _download_ticket_key(token),
        DOWNLOAD_TICKET_TTL_SECONDS,
        json.dumps({'pipeline_id': pipeline_id, 'user_id': user_id, 'file_path': file_path, 'kind': kind, 'version': version}),
    )
    return f'/api/v1/sc-pipeline/{pipeline_id}/downloads/{token}'


def _safe_download_name_part(value: object, fallback: str) -> str:
    text = str(value or '').strip() or fallback
    safe_text = ''.join('_' if char in '\\/:*?"<>| \t\r\n' else char for char in text).strip('_')
    return safe_text or fallback


def _report_download_filename(pipeline) -> str:
    report_step = next((step for step in pipeline.steps if step.step_type == 'report'), None)
    report_params = report_step.params if report_step and isinstance(report_step.params, dict) else {}
    metadata = pipeline.metadata_json or {}
    project_id = (
        report_params.get('project_id')
        or metadata.get('project_id')
        or pipeline.id
    )
    return f'{_safe_download_name_part(project_id, str(pipeline.id))}.zip'


def _cleanup_download_file(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _download_archive_name(relative_path: Path) -> str:
    return f'{DOWNLOAD_ANALYSIS_ROOT}/{relative_path.as_posix()}'


def _root_download_file_paths(output_root: Path) -> list[tuple[Path, str]]:
    return [
        (output_root / relative_path, archive_name)
        for relative_path, archive_name in ROOT_DOWNLOAD_FILES
    ]


def _collect_download_entries(output_root: Path) -> list[tuple[Path, str]]:
    output_root = output_root.resolve()
    entries: list[tuple[Path, str]] = []
    seen_archive_names: set[str] = set()

    def _add(file_path: Path, archive_name: str) -> None:
        boundary = output_root.parent.parent if output_root.parent.name == '.runs' else output_root
        if not file_path.resolve().is_relative_to(boundary.resolve()):
            return
        if archive_name not in seen_archive_names:
            entries.append((file_path, archive_name))
            seen_archive_names.add(archive_name)

    for file_path in output_files(output_root):
        if not file_path.is_file():
            continue
        relative_path = file_path.relative_to(output_root)
        if relative_path.parts and relative_path.parts[0] in EXCLUDED_DOWNLOAD_ROOT_NAMES:
            continue
        if relative_path in EXCLUDED_DOWNLOAD_RELATIVE_PATHS:
            continue
        if file_path.suffix.lower() in EXCLUDED_DOWNLOAD_SUFFIXES:
            continue
        _add(file_path, _download_archive_name(relative_path))

    for file_path, archive_name in _root_download_file_paths(output_root):
        if file_path.is_file():
            _add(file_path, archive_name)
    for relative_path, archive_name in REPORT_DOWNLOAD_FILES:
        file_path = output_root / relative_path
        if file_path.is_file():
            _add(file_path, archive_name)
    return entries


def _build_pipeline_results_zip(
    output_root: Path,
    zip_path: Path,
    entries: list[tuple[Path, str]] | None = None,
) -> None:
    if entries is None:
        entries = _collect_download_entries(output_root)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = zip_path.with_name(f'{zip_path.name}.{uuid4().hex}.tmp')
    _cleanup_download_file(temp_path)
    try:
        with zipfile.ZipFile(temp_path, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
            for file_path, archive_name in entries:
                archive.write(file_path, archive_name)
        temp_path.replace(zip_path)
    except Exception:
        _cleanup_download_file(temp_path)
        raise


def _latest_download_source_mtime(
    output_root: Path,
    entries: list[tuple[Path, str]] | None = None,
) -> float:
    if entries is None:
        entries = _collect_download_entries(output_root)
    return max((file_path.stat().st_mtime for file_path, _ in entries), default=0.0)


def _zip_has_required_root_files(output_root: Path, zip_path: Path) -> bool:
    required_files = [
        archive_name
        for file_path, archive_name in [
            *_root_download_file_paths(output_root),
            *((output_root / relative_path, archive_name) for relative_path, archive_name in REPORT_DOWNLOAD_FILES),
        ]
        if file_path.is_file()
    ]
    if not required_files:
        return True
    try:
        with zipfile.ZipFile(zip_path, 'r') as archive:
            names = set(archive.namelist())
    except zipfile.BadZipFile:
        return False
    return all(archive_name in names for archive_name in required_files)


def _ensure_pipeline_results_zip(output_root: Path, zip_path: Path) -> None:
    entries = _collect_download_entries(output_root)
    if (
        zip_path.exists()
        and zip_path.stat().st_mtime >= _latest_download_source_mtime(output_root, entries)
        and _zip_has_required_root_files(output_root, zip_path)
    ):
        return
    _build_pipeline_results_zip(output_root, zip_path, entries)


def _pipeline_file_url(pipeline_id: int, relative_path: Path) -> str:
    encoded_path = quote(relative_path.as_posix(), safe='/')
    return f'/api/v1/sc-pipeline/{pipeline_id}/files/{encoded_path}'


def _file_kind(path: Path) -> str:
    suffix = path.suffix.lower().lstrip('.')
    if suffix in {'html', 'htm'}:
        return 'html'
    if suffix in {'png', 'jpg', 'jpeg', 'gif', 'svg'}:
        return 'image'
    if suffix == 'pdf':
        return 'pdf'
    if suffix in {'csv', 'tsv', 'xls', 'xlsx'}:
        return 'table'
    if suffix == 'h5ad':
        return 'h5ad'
    if suffix == 'rds':
        return 'rds'
    return suffix or 'file'


def _is_previewable_file(path: Path) -> bool:
    return path.suffix.lower() in {'.html', '.htm', '.png', '.jpg', '.jpeg', '.gif', '.svg', '.pdf'}


def _is_hidden_relative_path(relative_path: Path) -> bool:
    return any(part.startswith('.') for part in relative_path.parts)


def _list_pipeline_output_files(output_root: Path, pipeline_id: int) -> list[dict]:
    output_root = output_root.resolve()
    files: list[dict] = []
    for file_path in sorted(output_files(output_root), key=lambda item: item.relative_to(output_root).as_posix()):
        if not file_path.is_file():
            continue
        relative_path = file_path.relative_to(output_root)
        if _is_hidden_relative_path(relative_path):
            continue
        if file_path.name in EXCLUDED_FILE_BROWSER_NAMES:
            continue
        stat = file_path.stat()
        url = _pipeline_file_url(pipeline_id, relative_path)
        if output_root.parent.name == '.runs':
            url += f'?version={output_root.name}'
        files.append(
            {
                'name': file_path.name,
                'path': relative_path.as_posix(),
                'directory': relative_path.parent.as_posix() if relative_path.parent.as_posix() != '.' else '',
                'size': stat.st_size,
                'modified_at': datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M:%S'),
                'kind': _file_kind(file_path),
                'download_url': url,
                'preview_url': url if _is_previewable_file(file_path) else None,
            }
        )
    return files


@router.get('/step-schemas', summary='获取单细胞各步骤参数 Schema 与模型列表', dependencies=[DependsJwtAuth])
async def get_step_schemas() -> ResponseModel:
    return response_base.success(
        data={
            'steps': {
                step_type: model.model_json_schema()
                for step_type, model in PARAM_MODELS.items()
            },
            'aliases': PARAM_ALIASES,
            'celltypist_models': list_celltypist_models(),
        }
    )


@router.post('', summary='创建分析项目', dependencies=[DependsJwtAuth])
async def create_pipeline(
    request: Request,
    db: CurrentSession,
    data: ScPipelineCreate,
) -> ResponseModel:
    user_id = request.user.id
    if not data.project_id:
        raise HTTPException(status_code=400, detail='请选择有效的数据项目')

    try:
        source_project = await asyncio.to_thread(
            source_project_service.inspect_project,
            data.project_id,
            platform=data.tissue,
        )
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail='数据项目不存在') from None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not source_project['valid']:
        raise HTTPException(status_code=400, detail='数据项目样本文件不完整，请仔细检查平台类型是否选择正确')

    data = data.model_copy(
        update={
            'data_path': source_project['path'],
            'is_multi_sample': source_project['sample_count'] > 1,
        }
    )
    extra_metadata = {
        'project_id': source_project['project_id'],
        'project_info': data.project_info,
        'tissue': data.tissue,
        'source_root': str(source_project_service.data_root),
        'samples': source_project['samples'],
        'excluded_samples': source_project.get('excluded_samples', []),
    }
    pipeline = await sc_pipeline_crud.create(db, user_id, data, extra_metadata=extra_metadata)
    return response_base.success(data={'id': pipeline.id})


@router.get('', summary='获取项目列表', dependencies=[DependsJwtAuth])
async def list_pipelines(
    request: Request,
    db: CurrentSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    keyword: str | None = None,
    status: str | None = None,
    species: str | None = None,
    step_type: Literal['data_load', 'cell_filter', 'cluster', 'marker_gene', 'cell_annotation', 'report'] | None = None,
    report: Literal['ready', 'missing'] | None = None,
) -> ResponseModel:
    filters = dict(keyword=keyword, status=status, species=species, step_type=step_type,
                   report=None if report is None else report == 'ready')
    pipelines = await sc_pipeline_crud.list_by_user(
        db, request.user.id, offset=(page - 1) * page_size, limit=page_size, **filters,
    )
    total = await sc_pipeline_crud.count_by_user(db, request.user.id, **filters)
    responses = [ScPipelineListResponse.model_validate(p) for p in pipelines]
    for response in responses:
        _sort_response_steps(response)
    return response_base.success(data={'items': responses, 'total': total, 'page': page, 'page_size': page_size})


@router.get('/source-projects', summary='获取可用单细胞数据项目', dependencies=[DependsJwtAuth])
async def list_source_projects(
    keyword: str | None = Query(default=None, description='按项目编号搜索'),
    limit: int = Query(default=20, ge=1, le=200, description='最大返回数量'),
) -> ResponseModel:
    projects = await asyncio.to_thread(
        source_project_service.list_projects,
        keyword,
        limit,
    )
    return response_base.success(data=projects)


@router.get('/source-projects/{project_id}', summary='获取单细胞数据项目详情', dependencies=[DependsJwtAuth])
async def get_source_project(
    project_id: str,
    platform: str | None = Query(default=None, description='平台类型: 10x、C4、SeekSoul'),
) -> ResponseModel:
    try:
        project = await asyncio.to_thread(source_project_service.inspect_project, project_id, platform=platform)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail='数据项目不存在') from None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return response_base.success(data=project)


@router.get('/marker-dict', summary='获取常见细胞类型 Marker', dependencies=[DependsJwtAuth])
async def get_marker_dict(organism: str | None = Query(default=None, description='物种: human 或 mouse')) -> ResponseModel:
    try:
        markers = await asyncio.to_thread(ScanpyPipelineRunner.load_marker_dict, organism)
    except ScPipelineRunnerError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return response_base.success(data=markers)


def _inject_live_step_logs(pipeline, user_id: int, steps: list[StepResponse]) -> None:
    for step in steps:
        if step.status == 'error' and step.error_message:
            result_data = dict(step.result_data or {})
            if not result_data.get('logs'):
                completed_at = step.completed_at.strftime('%Y-%m-%d %H:%M:%S') if step.completed_at else datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                result_data['logs'] = [f'[{completed_at}] {step.error_message}']
            step.result_data = result_data
            continue

        if step.status != 'running':
            continue

        result_data = dict(step.result_data or {})
        model_step = next(item for item in pipeline.steps if item.step_index == step.step_index)
        attempt_root = output_version_root(pipeline_output_root(pipeline, user_id), model_step.task_id)
        live_logs = ScanpyPipelineRunner(pipeline, user_id, output_root=attempt_root).read_step_logs(step.step_type)
        if live_logs:
            result_data['logs'] = live_logs
        elif not result_data.get('logs'):
            started_at = step.started_at.strftime('%Y-%m-%d %H:%M:%S') if step.started_at else datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            result_data['logs'] = [f'[{started_at}] 步骤 {step.step_type} 已提交，等待 worker 输出运行日志...']
        step.result_data = result_data


# Recovery runs independently in Celery; GET endpoints never mutate execution state.
def _sort_response_steps(response: ScPipelineResponse | ScPipelineListResponse) -> None:
    response.steps.sort(key=lambda step: step.step_index)


def _pipeline_is_running(payload: dict) -> bool:
    return payload.get('status') in ACTIVE_STATUSES or any(
        step.get('status') in ACTIVE_STATUSES
        for step in payload.get('steps', [])
        if isinstance(step, dict)
    )


def _read_live_log_chunk(path: Path, offset: int) -> tuple[list[str], int, bool] | None:
    if not path.is_file():
        return None
    with path.open('rb') as handle:
        handle.seek(offset)
        chunk = b''.join(handle.readlines(64 * 1024))
        next_offset = handle.tell()
    logs = chunk.decode('utf-8', errors='replace').splitlines()
    log_more = path.stat().st_size > next_offset
    return logs, next_offset, log_more


async def _pipeline_event_payload(pipeline_id: int, user_id: int, *, log_cursors: dict | None = None) -> dict | None:
    async with async_db_session() as db:
        pipeline = await sc_pipeline_crud.get_by_id(db, pipeline_id, summary=True)
        if not pipeline or pipeline.user_id != user_id:
            return None
        steps = []
        for step in sorted(pipeline.steps, key=lambda item: item.step_index):
            item = {
                'step_index': step.step_index, 'step_type': step.step_type, 'status': step.status,
                'task_id': step.task_id, 'result_version': step.result_version,
                'error_message': step.error_message,
                'completed_at': step.completed_at.isoformat() if step.completed_at else None,
            }
            if step.task_id and log_cursors is not None and (step.status in ACTIVE_STATUSES or step.task_id in log_cursors):
                path = output_version_root(pipeline_output_root(pipeline, user_id), step.task_id) / f'.{step.step_type}.live.log'
                offset = log_cursors.get(step.task_id, 0)
                chunk_result = await asyncio.to_thread(_read_live_log_chunk, path, offset)
                if chunk_result is not None:
                    logs, next_offset, log_more = chunk_result
                    log_cursors[step.task_id] = next_offset
                    item['logs'] = logs
                    item['log_more'] = log_more
                    item['log_reset'] = offset == 0
            steps.append(item)
        return {'id': pipeline.id, 'partial': True, 'status': pipeline.status,
                'current_step': pipeline.current_step, 'updated_at': pipeline.updated_at.isoformat(), 'steps': steps}


@router.get('/{pipeline_id}', summary='获取项目详情', dependencies=[DependsJwtAuth])
async def get_pipeline(
    request: Request,
    db: CurrentSession,
    pipeline_id: int,
) -> ResponseModel:
    user_id = request.user.id
    pipeline = await sc_pipeline_crud.get_by_id(db, pipeline_id)
    if not pipeline or pipeline.user_id != user_id:
        raise HTTPException(status_code=404, detail='项目不存在')
    response = ScPipelineResponse.model_validate(pipeline)
    _sort_response_steps(response)
    await asyncio.to_thread(_inject_live_step_logs, pipeline, user_id, response.steps)
    return response_base.success(data=response)


@router.get('/{pipeline_id}/status', summary='获取流程执行状态', dependencies=[DependsJwtAuth])
async def get_pipeline_status(request: Request, pipeline_id: int) -> ResponseModel:
    payload = await _pipeline_event_payload(pipeline_id, request.user.id)
    if payload is None:
        raise HTTPException(status_code=404, detail='项目不存在')
    return response_base.success(data=payload)


@router.get('/{pipeline_id}/events', summary='监听单细胞流程状态事件', dependencies=[DependsJwtAuth])
async def stream_pipeline_events(
    request: Request,
    pipeline_id: int,
) -> StreamingResponse:
    user_id = request.user.id

    async def event_generator():
        import time

        last_payload: str | None = None
        log_cursors: dict[str, int] = {}
        last_emit = time.monotonic()
        while True:
            if await request.is_disconnected():
                break

            payload = await _pipeline_event_payload(pipeline_id, user_id, log_cursors=log_cursors)
            if payload is None:
                error_payload = json.dumps({'detail': '项目不存在'}, ensure_ascii=False)
                yield f'event: error\ndata: {error_payload}\n\n'
                break

            payload_text = json.dumps(payload, ensure_ascii=False)
            if payload_text != last_payload:
                yield f'event: pipeline\ndata: {payload_text}\n\n'
                last_payload = payload_text
                last_emit = time.monotonic()
            elif time.monotonic() - last_emit >= 15.0:
                yield ': ping\n\n'
                last_emit = time.monotonic()

            if not _pipeline_is_running(payload) and not any(step.get('log_more') for step in payload['steps']):
                break

            await asyncio.sleep(2)

    return StreamingResponse(
        event_generator(),
        media_type='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'X-Accel-Buffering': 'no',
        },
    )


@router.put('/{pipeline_id}', summary='更新项目信息', dependencies=[DependsJwtAuth])
async def update_pipeline(
    request: Request,
    db: CurrentSession,
    pipeline_id: int,
    data: ScPipelineUpdate,
) -> ResponseModel:
    user_id = request.user.id
    pipeline = await sc_pipeline_crud.get_by_id(db, pipeline_id, for_update=True)
    if not pipeline or pipeline.user_id != user_id:
        raise HTTPException(status_code=404, detail='项目不存在')
    changed = data.model_dump(exclude_unset=True)
    if 'data_path' in changed and changed['data_path'] != pipeline.data_path:
        raise HTTPException(status_code=400, detail='数据来源由所选项目确定；更换数据请新建分析项目')
    if changed.get('species') and changed['species'] != pipeline.species:
        if any(step.status != 'pending' or step.result_version for step in pipeline.steps):
            raise HTTPException(status_code=409, detail='已有分析记录，更换物种请新建分析项目')
    await sc_pipeline_crud.update(db, pipeline, data)
    return response_base.success()


@router.delete('/{pipeline_id}', summary='删除项目', dependencies=[DependsJwtAuth])
async def delete_pipeline(
    request: Request,
    db: CurrentSession,
    pipeline_id: int,
) -> ResponseModel:
    user_id = request.user.id
    pipeline = await sc_pipeline_crud.get_by_id(db, pipeline_id, for_update=True)
    if not pipeline or pipeline.user_id != user_id:
        raise HTTPException(status_code=404, detail='项目不存在')
    if pipeline.status in ACTIVE_STATUSES or any(step.status in ACTIVE_STATUSES for step in pipeline.steps):
        raise HTTPException(status_code=409, detail='项目正在执行，请等待任务结束后再删除')
    try:
        with execution_lock(pipeline_output_root(pipeline, user_id)):
            await sc_pipeline_crud.delete(db, pipeline)
    except BlockingIOError as exc:
        raise HTTPException(status_code=409, detail='项目分析进程仍在执行，请等待结束') from exc
    try:
        await asyncio.to_thread(cleanup_pipeline_output, pipeline, user_id)
    except Exception as exc:
        log.warning(f'删除单细胞流程目录清理失败: pipeline_id={pipeline_id}, error={exc}')
    return response_base.success()


@router.get('/{pipeline_id}/step/{step_index}', summary='获取步骤详情', dependencies=[DependsJwtAuth])
async def get_step(
    request: Request,
    db: CurrentSession,
    pipeline_id: int,
    step_index: int,
) -> ResponseModel:
    user_id = request.user.id
    pipeline = await sc_pipeline_crud.get_by_id(db, pipeline_id)
    if not pipeline or pipeline.user_id != user_id:
        raise HTTPException(status_code=404, detail='项目不存在')

    step = await sc_pipeline_crud.get_step(db, pipeline_id, step_index)
    if not step:
        raise HTTPException(status_code=404, detail='步骤不存在')

    response = StepResponse.model_validate(step)
    await asyncio.to_thread(_inject_live_step_logs, pipeline, user_id, [response])
    return response_base.success(data=response)


def _rollback_output_version_for_rerun(
    pipeline,
    *,
    step_index: int,
    step_type: str,
    effective_params: dict,
) -> None:
    """Keep pipeline output_version consistent with surviving steps when downstream steps are invalidated."""
    has_downstream = any(item.step_index > step_index for item in pipeline.steps)
    if not has_downstream:
        return
    metadata = dict(pipeline.metadata_json or {})
    if 'output_version' not in metadata:
        return

    reuse_current = step_type == 'cluster' or (
        step_type == 'cell_annotation' and effective_params.get('annotation_action') == 'manual_revision'
    )
    if reuse_current or step_index == 0:
        candidates = [
            item
            for item in sorted(pipeline.steps, key=lambda s: s.step_index, reverse=True)
            if item.step_index <= step_index and item.result_version
        ]
    else:
        candidates = [
            item
            for item in sorted(pipeline.steps, key=lambda s: s.step_index, reverse=True)
            if item.step_index < step_index and item.result_version
        ]

    if candidates:
        metadata['output_version'] = candidates[0].result_version
    else:
        metadata.pop('output_version', None)
    pipeline.metadata_json = metadata


@router.post('/{pipeline_id}/step/{step_index}/run', summary='执行指定步骤', dependencies=[DependsJwtAuth])
async def run_step(
    request: Request,
    db: CurrentSession,
    pipeline_id: int,
    step_index: int,
    data: StepRunRequest,
) -> ResponseModel:
    user_id = request.user.id
    pipeline = await sc_pipeline_crud.get_by_id(db, pipeline_id, for_update=True)
    if not pipeline or pipeline.user_id != user_id:
        raise HTTPException(status_code=404, detail='项目不存在')
    if pipeline.status in ACTIVE_STATUSES or any(item.status in ACTIVE_STATUSES for item in pipeline.steps):
        raise HTTPException(status_code=409, detail='项目已有步骤正在执行，请勿重复提交')

    step = await sc_pipeline_crud.get_step(db, pipeline_id, step_index)
    if not step:
        raise HTTPException(status_code=404, detail='步骤不存在')
    if step_index > 0:
        previous_step = await sc_pipeline_crud.get_step(db, pipeline_id, step_index - 1)
        if not previous_step or previous_step.status not in {'completed', 'skipped'}:
            raise HTTPException(status_code=400, detail='请先完成前置步骤')

    raw_params = dict(data.params)
    is_aux_plot = step.step_type == 'cell_annotation' and raw_params.get('annotation_action') == 'plot_marker_expression'
    effective_params = {**(step.params or {}), **raw_params} if is_aux_plot else raw_params
    if step.step_type == 'report':
        effective_params.setdefault('project_id', (pipeline.metadata_json or {}).get('project_id') or '')
    try:
        effective_params = validate_step_params(step.step_type, effective_params)
        if step.step_type == 'data_load':
            validate_pipeline_sample_names(pipeline, effective_params)
    except (ValidationError, ValueError, ScPipelineRunnerError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    submitted_at = datetime.now()
    task_id = str(uuid4())
    context = {
        'auxiliary': True, 'previous_status': step.status, 'previous_params': step.params,
        'previous_error_message': step.error_message,
        'previous_completed_at': step.completed_at.isoformat() if step.completed_at else None,
    } if is_aux_plot else None
    try:
        # Prevent a new submission while an orphaned scientific process still owns this project.
        with execution_lock(pipeline_output_root(pipeline, user_id)):
            if not is_aux_plot:
                for item in pipeline.steps:
                    if item.step_index > step_index:
                        item.status = 'pending'
                        item.result_path = item.result_data = item.result_version = None
                        item.error_message = item.task_id = None
                        item.started_at = item.completed_at = item.queued_at = item.published_at = None
                        item.execution_context = None
                pipeline.current_step = min(pipeline.current_step, step_index)
                _rollback_output_version_for_rerun(
                    pipeline,
                    step_index=step_index,
                    step_type=step.step_type,
                    effective_params=effective_params,
                )
            pipeline.status = 'running'
            pipeline.updated_at = submitted_at
            step.status = 'queued'
            step.params = effective_params
            step.task_id = task_id
            step.queued_at = submitted_at
            step.published_at = step.started_at = step.completed_at = None
            step.worker_hostname = step.error_message = None
            step.execution_context = context
            step.result_data = {
                **(step.result_data or {}),
                'logs': [f'[{submitted_at:%Y-%m-%d %H:%M:%S}] 步骤已提交，等待 worker 执行...'],
            }
            await db.commit()
    except BlockingIOError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail='项目分析进程仍在执行，请等待结束') from exc
    except Exception:
        await db.rollback()
        raise

    # The queued row is durable. A broker outage leaves it available to the recovery task.
    try:
        await asyncio.to_thread(
            run_sc_pipeline_step.apply_async,
            args=(pipeline_id, user_id, step_index, effective_params), task_id=task_id,
        )
        await db.execute(published_statement(step.id, task_id))
        await db.commit()
    except Exception as exc:
        await db.rollback()
        log.warning(f'投递单细胞流程 Celery 任务失败，等待恢复任务重试: step_id={step.id}, task_id={task_id}, error={exc}')
        return response_base.success(data={
            'message': '任务已保存，队列暂不可用，将自动重试投递', 'step_id': step.id, 'task_id': task_id,
        })
    return response_base.success(data={'message': '任务已提交', 'step_id': step.id, 'task_id': task_id})


@router.post('/{pipeline_id}/step/{step_index}/cancel', summary='取消正在执行的分析步骤', dependencies=[DependsJwtAuth])
async def cancel_pipeline_step(
    request: Request,
    db: CurrentSession,
    pipeline_id: int,
    step_index: int,
) -> ResponseModel:
    user_id = request.user.id
    pipeline = await sc_pipeline_crud.get_by_id(db, pipeline_id, for_update=True)
    if not pipeline or pipeline.user_id != user_id:
        raise HTTPException(status_code=404, detail='项目不存在')

    step = next((item for item in pipeline.steps if item.step_index == step_index), None)
    if not step:
        raise HTTPException(status_code=404, detail='步骤不存在')
    if step.status not in ACTIVE_STATUSES:
        raise HTTPException(status_code=409, detail='当前步骤未在运行，无法取消')

    celery_task_id = step.task_id
    context = step.execution_context or {}
    if context.get('auxiliary'):
        previous_status = context.get('previous_status') or 'pending'
        step.status = previous_status if previous_status in {'completed', 'pending', 'error'} else 'pending'
        if 'previous_params' in context:
            step.params = context['previous_params']
        previous_completed_at = context.get('previous_completed_at')
        step.completed_at = datetime.fromisoformat(previous_completed_at) if previous_completed_at else None
        step.error_message = '标记基因表达绘图已由用户取消'
    else:
        step.status = 'error'
        step.error_message = '任务已由用户取消'
        step.completed_at = datetime.now()
    step.execution_context = None

    statuses = [item.status for item in pipeline.steps]
    pipeline.status = (
        'running' if any(value in ACTIVE_STATUSES for value in statuses)
        else 'error' if 'error' in statuses
        else 'completed' if statuses and all(value in {'completed', 'skipped'} for value in statuses)
        else 'in_progress'
    )
    pipeline.updated_at = datetime.now()
    await db.commit()

    if celery_task_id:
        try:
            await asyncio.to_thread(
                run_sc_pipeline_step.app.control.revoke,
                celery_task_id,
                terminate=True,
                signal='SIGTERM',
            )
        except Exception as exc:
            log.warning(f'撤销单细胞流程 Celery 任务失败: task_id={celery_task_id}, error={exc}')

    return response_base.success(data={'step_index': step.step_index, 'status': step.status})


def _select_pipeline_files(root: Path, pipeline_id: int, requested_paths: list[str] | None) -> list[tuple[str, Path, int]]:
    available_files = _list_pipeline_output_files(root, pipeline_id)
    if not available_files:
        raise HTTPException(status_code=404, detail='没有可保存的结果文件')

    available_map = {item['path']: item for item in available_files}
    if requested_paths:
        selected_paths: list[str] = []
        seen: set[str] = set()
        for raw_path in requested_paths:
            cleaned = raw_path.strip().lstrip('/')
            if cleaned not in available_map:
                raise HTTPException(status_code=400, detail=f'结果文件不存在: {raw_path}')
            if cleaned not in seen:
                seen.add(cleaned)
                selected_paths.append(cleaned)
    else:
        selected_paths = [item['path'] for item in available_files]

    source_files: list[tuple[str, Path, int]] = []
    for rel_path in selected_paths:
        try:
            resolved = checked_output_path(root, rel_path)
        except ScPipelineRunnerError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        source_files.append((rel_path, resolved, int(available_map[rel_path]['size'])))

    return source_files


@router.post('/{pipeline_id}/save-to-mydata', summary='保存流程结果文件到我的数据', dependencies=[DependsJwtAuth])
async def save_pipeline_files_to_mydata(
    request: Request,
    db: CurrentSession,
    pipeline_id: int,
    body: SavePipelineToMyDataRequest | None = None,
) -> ResponseModel:
    user_id = request.user.id
    pipeline = await sc_pipeline_crud.get_by_id(db, pipeline_id)
    if not pipeline or pipeline.user_id != user_id:
        raise HTTPException(status_code=404, detail='项目不存在')
    if pipeline.status in ACTIVE_STATUSES or any(item.status in ACTIVE_STATUSES for item in pipeline.steps):
        raise HTTPException(status_code=409, detail='请等待当前步骤结束后再保存结果')

    runner = ScanpyPipelineRunner(pipeline, user_id)
    source_files = await asyncio.to_thread(
        _select_pipeline_files, runner.output_root, pipeline.id, body.file_paths if body else None,
    )
    folder_name = (body.folder_name if body else None) or pipeline.name or f'sc_pipeline_{pipeline.id}'
    parent_id = body.parent_id if body else None
    try:
        result = await user_file_service.save_directory_files_to_mydata(
            db,
            user_id,
            source_files,
            folder_name,
            parent_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return response_base.success(data=result)


_PIPELINE_ZIP_LOCKS: dict[int, asyncio.Lock] = {}


async def _prepare_pipeline_results_zip(db: CurrentSession, pipeline_id: int, user_id: int):
    # Do NOT hold SELECT ... FOR UPDATE while compressing multi-GB results on disk.
    pipeline = await sc_pipeline_crud.get_by_id(db, pipeline_id)
    if not pipeline or pipeline.user_id != user_id:
        raise HTTPException(status_code=404, detail='项目不存在')
    if pipeline.status in ACTIVE_STATUSES or any(step.status in ACTIVE_STATUSES for step in pipeline.steps):
        raise HTTPException(status_code=409, detail='请等待当前步骤结束后再下载结果')
    if any(step.status not in {'completed', 'skipped'} for step in pipeline.steps):
        raise HTTPException(status_code=409, detail='请完成当前流程后再下载全部结果')

    runner = ScanpyPipelineRunner(pipeline, user_id)
    last_step = max(pipeline.steps, key=lambda item: item.step_index)
    version = _safe_download_name_part(last_step.task_id, pipeline.updated_at.strftime('%Y%m%d%H%M%S%f'))
    zip_path = runner.output_root / '.downloads' / f'sc_pipeline_results_{version}.zip'
    local_lock = _PIPELINE_ZIP_LOCKS.setdefault(pipeline_id, asyncio.Lock())
    async with local_lock:
        await asyncio.to_thread(_ensure_pipeline_results_zip, runner.output_root, zip_path)
        zip_path.touch()
    return pipeline, zip_path


@router.get('/{pipeline_id}/download-results', summary='下载单细胞流程分析结果', dependencies=[DependsJwtAuth])
async def download_pipeline_results(
    request: Request,
    db: CurrentSession,
    pipeline_id: int,
) -> FileResponse:
    pipeline, zip_path = await _prepare_pipeline_results_zip(db, pipeline_id, request.user.id)
    return FileResponse(
        path=str(zip_path),
        filename=_report_download_filename(pipeline),
        media_type='application/zip',
        content_disposition_type='attachment',
    )


@router.post('/{pipeline_id}/download-results-ticket', summary='准备单细胞分析结果下载', dependencies=[DependsJwtAuth])
async def prepare_pipeline_results_download(request: Request, db: CurrentSession, pipeline_id: int) -> ResponseModel:
    pipeline, zip_path = await _prepare_pipeline_results_zip(db, pipeline_id, request.user.id)
    relative_path = zip_path.relative_to(ScanpyPipelineRunner(pipeline, pipeline.user_id).output_root)
    download_url = await _create_download_ticket(
        pipeline_id=pipeline_id,
        user_id=request.user.id,
        file_path=relative_path.as_posix(),
        kind='zip',
        version=(pipeline.metadata_json or {}).get('output_version'),
    )
    return response_base.success(data={'download_url': download_url})


@router.get('/{pipeline_id}/files-tree', summary='获取单细胞流程结果文件列表', dependencies=[DependsJwtAuth])
async def list_pipeline_result_files(
    request: Request,
    db: CurrentSession,
    pipeline_id: int,
) -> ResponseModel:
    user_id = request.user.id
    pipeline = await sc_pipeline_crud.get_by_id(db, pipeline_id)
    if not pipeline or pipeline.user_id != user_id:
        raise HTTPException(status_code=404, detail='项目不存在')

    runner = ScanpyPipelineRunner(pipeline, user_id)
    files = await asyncio.to_thread(_list_pipeline_output_files, runner.output_root, pipeline.id)
    return response_base.success(data={'files': files})


@router.post('/{pipeline_id}/file-download-ticket', summary='获取单细胞结果文件下载地址', dependencies=[DependsJwtAuth])
async def create_pipeline_file_download_ticket(
    request: Request,
    db: CurrentSession,
    pipeline_id: int,
    data: PipelineFileDownloadRequest,
) -> ResponseModel:
    pipeline = await sc_pipeline_crud.get_by_id(db, pipeline_id)
    if not pipeline or pipeline.user_id != request.user.id:
        raise HTTPException(status_code=404, detail='项目不存在')
    runner = ScanpyPipelineRunner(pipeline, pipeline.user_id)
    if data.version:
        runner.output_root = output_version_root(pipeline_output_root(pipeline, pipeline.user_id), data.version)
    try:
        full_path = runner.resolve_output_file(data.file_path)
    except ScPipelineRunnerError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    relative_path = full_path.relative_to(runner.output_root)
    download_url = await _create_download_ticket(
        pipeline_id=pipeline_id,
        user_id=request.user.id,
        file_path=relative_path.as_posix(),
        version=data.version or (pipeline.metadata_json or {}).get('output_version'),
    )
    return response_base.success(data={'download_url': download_url})


@router.get('/{pipeline_id}/downloads/{token}', summary='下载单细胞结果文件')
async def download_pipeline_file_with_ticket(db: CurrentSession, pipeline_id: int, token: str) -> FileResponse:
    if len(token) != 43 or not all(char.isalnum() or char in '-_' for char in token):
        raise HTTPException(status_code=404, detail='下载地址无效或已过期')
    raw_ticket = await redis_client.get(_download_ticket_key(token))
    if not raw_ticket:
        raise HTTPException(status_code=404, detail='下载地址无效或已过期')
    try:
        ticket = json.loads(raw_ticket)
        ticket_user_id = int(ticket['user_id'])
        ticket_pipeline_id = int(ticket['pipeline_id'])
        file_path = str(ticket['file_path'])
        kind = ticket['kind']
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=404, detail='下载地址无效或已过期') from exc
    if ticket_pipeline_id != pipeline_id or kind not in {'file', 'zip'}:
        raise HTTPException(status_code=404, detail='下载地址无效或已过期')
    pipeline = await sc_pipeline_crud.get_by_id(db, pipeline_id)
    if not pipeline or pipeline.user_id != ticket_user_id:
        raise HTTPException(status_code=404, detail='项目不存在')
    runner = ScanpyPipelineRunner(pipeline, pipeline.user_id)
    runner.output_root = output_version_root(pipeline_output_root(pipeline, pipeline.user_id), ticket.get('version'))
    if kind == 'zip':
        relative_path = Path(file_path)
        if relative_path.parent != Path('.downloads') or not relative_path.name.startswith('sc_pipeline_results_') or relative_path.suffix != '.zip':
            raise HTTPException(status_code=404, detail='下载地址无效或已过期')
        download_root = (runner.output_root / '.downloads').resolve()
        full_path = (download_root / relative_path.name).resolve()
        if download_root.parent != runner.output_root.resolve() or full_path.parent != download_root:
            raise HTTPException(status_code=404, detail='下载地址无效或已过期')
        if not full_path.is_file():
            raise HTTPException(status_code=404, detail='文件不存在')
        filename = _report_download_filename(pipeline)
    else:
        try:
            full_path = runner.resolve_output_file(file_path)
        except ScPipelineRunnerError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        filename = full_path.name
    return FileResponse(
        path=str(full_path),
        filename=filename,
        media_type=mimetypes.guess_type(filename)[0] or 'application/octet-stream',
        content_disposition_type='attachment',
        headers={
            'Cache-Control': 'private, no-store',
            'Referrer-Policy': 'no-referrer',
            'X-Content-Type-Options': 'nosniff',
        },
    )


@router.get(
    '/{pipeline_id}/files/{file_path:path}',
    summary='获取单细胞流程结果文件',
    dependencies=[DependsJwtAuth],
)
async def get_pipeline_file(
    request: Request,
    db: CurrentSession,
    pipeline_id: int,
    file_path: Annotated[str, PathParam(description='结果文件相对路径')],
    version: Annotated[str | None, Query(max_length=50, pattern=r'^[A-Za-z0-9_-]+$')] = None,
) -> FileResponse:
    pipeline = await sc_pipeline_crud.get_by_id(db, pipeline_id)
    if not pipeline or pipeline.user_id != request.user.id:
        raise HTTPException(status_code=404, detail='项目不存在')
    try:
        runner = ScanpyPipelineRunner(pipeline, pipeline.user_id)
        if version:
            runner.output_root = output_version_root(pipeline_output_root(pipeline, pipeline.user_id), version)
        full_path = runner.resolve_output_file(file_path)
    except ScPipelineRunnerError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    preview_suffixes = {'.png', '.jpg', '.jpeg', '.gif', '.pdf'}
    media_type = mimetypes.guess_type(full_path.name)[0] or 'application/octet-stream'
    suffix = full_path.suffix.lower()
    disposition = 'inline' if suffix in preview_suffixes else 'attachment'
    headers = {'X-Content-Type-Options': 'nosniff'}
    if suffix in {'.html', '.htm', '.svg'}:
        headers.update(
            {
                'Cache-Control': 'no-store, max-age=0',
                'Content-Security-Policy': "sandbox; default-src 'none'",
            }
        )
    return FileResponse(
        path=str(full_path),
        filename=full_path.name,
        media_type=media_type,
        content_disposition_type=disposition,
        headers=headers,
    )
