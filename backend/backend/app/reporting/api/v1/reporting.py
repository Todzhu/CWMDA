import asyncio
import mimetypes
import re
import shutil

from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from backend.app.reporting.crud import report_job_crud, single_cell_qc_crud
from backend.app.reporting.model import ReportJob
from backend.app.reporting.schema import (
    ReportJobCreate,
    ReportJobDetail,
    ReportJobListItem,
    ReportJobListResponse,
    SingleCellQcDetail,
)
from backend.app.reporting.service import reporting_service
from backend.app.reporting.service.job_control import ACTIVE_REPORT_STATUSES
from backend.app.reporting.service.pdf_renderer import generate_report_pdf
from backend.app.task.tasks.reporting import cleanup_report_output_dir, run_mock_report
from backend.common.log import log
from backend.common.response.response_schema import ResponseModel, response_base
from backend.common.security.jwt import DependsJwtAuth
from backend.database.db import CurrentSession
from backend.utils.timezone import timezone

router = APIRouter()
PDF_GENERATOR_VERSION = '20260525-3'
_PDF_GENERATION_LOCKS: dict[int, asyncio.Lock] = {}


def _is_pdf_ready(job: ReportJob) -> bool:
    if job.report_pdf_path:
        return True
    if job.project_type != 'single_cell_qc' and job.status == 'completed' and job.output_dir:
        return (Path(job.output_dir) / 'report.pdf').is_file()
    return False


async def dispatch_report_job(db: CurrentSession, job: ReportJob) -> None:
    try:
        celery_result = run_mock_report.delay(job.id)
        job.task_id = celery_result.id
        await db.commit()
        await db.refresh(job)
    except Exception as exc:
        log.exception(f'报表任务提交失败: job_id={job.id}')
        job.status = 'failed'
        job.error_message = '任务提交失败，请联系管理员'
        await db.commit()
        raise HTTPException(status_code=500, detail='报表任务提交失败') from exc


@router.post('/jobs', summary='创建报表任务', dependencies=[DependsJwtAuth])
async def create_report_job(request: Request, db: CurrentSession, data: ReportJobCreate) -> ResponseModel:
    user_id = request.user.id
    if data.case_name == data.control_name:
        raise HTTPException(status_code=400, detail='实验组和对照组名称不能相同')

    job = ReportJob(
        user_id=user_id,
        project_type=data.project_type,
        project_name=data.project_name,
        project_id=data.project_id,
        report_date=data.report_date,
        client_org=data.client_org,
        client_name=data.client_name,
        remark=data.remark,
        case_name=data.case_name,
        n_case=data.n_case,
        control_name=data.control_name,
        n_control=data.n_control,
        status='pending',
        output_dir='',
    )
    await report_job_crud.create(db, job)
    output_dir = reporting_service.build_output_dir(user_id, job.id)
    output_dir.mkdir(parents=True, exist_ok=True)
    job.output_dir = str(output_dir)
    await db.commit()
    await db.refresh(job)

    await dispatch_report_job(db, job)

    return response_base.success(data={'id': job.id, 'status': job.status})


@router.get('/jobs', summary='获取报表任务列表', dependencies=[DependsJwtAuth])
async def list_report_jobs(
    request: Request,
    db: CurrentSession,
    status: str | None = Query(default=None, description='任务状态'),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> ResponseModel:
    user_id = request.user.id
    items, total = await report_job_crud.list_by_user(db, user_id, page, page_size, status)
    data = [
        ReportJobListItem.model_validate(item).model_copy(update={
            'report_url': reporting_service.build_report_url(item.id) if item.report_html_path else None,
            'pdf_ready': _is_pdf_ready(item),
            'single_cell_sample_count': (
                item.single_cell_qc.total_samples if item.single_cell_qc is not None else None
            ),
        })
        for item in items
    ]
    return response_base.success(data=ReportJobListResponse(items=data, total=total, page=page, page_size=page_size))


def _build_report_job_detail(
    job: ReportJob,
    single_cell_detail: SingleCellQcDetail | None,
) -> ReportJobDetail:
    payload = ReportJobListItem.model_validate(job).model_dump()
    payload.update({
        'user_id': job.user_id,
        'report_url': reporting_service.build_report_url(job.id) if job.report_html_path else None,
        'pdf_ready': _is_pdf_ready(job),
        'single_cell_qc': single_cell_detail,
    })
    return ReportJobDetail.model_validate(payload)


@router.get('/jobs/{job_id}', summary='获取报表任务详情', dependencies=[DependsJwtAuth])
async def get_report_job(request: Request, db: CurrentSession, job_id: int) -> ResponseModel:
    user_id = request.user.id
    job = await report_job_crud.get_by_id(db, job_id)
    if not job or job.user_id != user_id:
        raise HTTPException(status_code=404, detail='报表任务不存在')
    single_cell_detail = None
    if job.single_cell_qc is not None:
        config = await single_cell_qc_crud.get_by_job_id(db, job.id)
        single_cell_detail = SingleCellQcDetail(
            report_no=config.report_no,
            report_title=config.report_title,
            main_project_no=config.main_project_no,
            species=config.species,
            platform=config.platform,
            stage=config.stage,
            current_sample=config.current_sample,
            completed_samples=config.completed_samples,
            total_samples=config.total_samples,
            samples=[
                {
                    'sample_id': sample.sample_id,
                    'execution_order': sample.execution_order,
                    'status': sample.status,
                    'error_message': sample.error_message,
                }
                for sample in config.samples
            ],
        )
    detail = _build_report_job_detail(job, single_cell_detail)
    return response_base.success(data=detail)


@router.get('/jobs/{job_id}/report.pdf', summary='下载 PDF 报表', dependencies=[DependsJwtAuth])
async def download_report_pdf(request: Request, db: CurrentSession, job_id: int) -> FileResponse:
    user_id = request.user.id
    job = await report_job_crud.get_by_id(db, job_id)
    if not job or job.user_id != user_id:
        raise HTTPException(status_code=404, detail='报表任务不存在')
    if job.status != 'completed':
        raise HTTPException(status_code=400, detail='报表尚未生成完成')
    if not job.output_dir:
        raise HTTPException(status_code=404, detail='报表输出目录不存在')

    if job.project_type == 'single_cell_qc':
        if not job.report_pdf_path:
            raise HTTPException(status_code=404, detail='PDF 报表不存在')
        pdf_path = Path(job.report_pdf_path).resolve()
        expected = reporting_service.resolve_report_file(job.output_dir, 'report.pdf')
        if pdf_path != expected or not pdf_path.is_file():
            raise HTTPException(status_code=404, detail='PDF 报表不存在')
        config = await single_cell_qc_crud.get_by_job_id(db, job.id)
        if config is None:
            raise HTTPException(status_code=404, detail='单细胞质控报告配置不存在')
        safe_title = re.sub(r'[^\w\u4e00-\u9fff-]+', '-', config.report_title).strip('-')[:80] or 'report'
        filename = quote(f'{safe_title}-{config.report_no}.pdf')
        return FileResponse(
            path=pdf_path,
            media_type='application/pdf',
            headers={'Content-Disposition': f"attachment; filename*=UTF-8''{filename}"},
        )

    try:
        report_html = reporting_service.resolve_report_file(job.output_dir, 'report.html')
        pdf_path = reporting_service.resolve_report_file(job.output_dir, 'report.pdf')
    except ValueError as exc:
        raise HTTPException(status_code=400, detail='报表文件路径无效') from exc
    if not report_html.exists() or not report_html.is_file():
        raise HTTPException(status_code=404, detail='报表文件不存在')

    def _needs_pdf_regen() -> bool:
        if not pdf_path.exists() or pdf_path.stat().st_mtime < report_html.stat().st_mtime:
            return True
        version_path = pdf_path.with_suffix('.version')
        return not version_path.exists() or version_path.read_text(encoding='utf-8') != PDF_GENERATOR_VERSION

    if _needs_pdf_regen():
        import asyncio

        from backend.common.execution.locks import redis_lock

        lock_key = f'fba:reporting:pdf:{job.id}'
        local_lock = _PDF_GENERATION_LOCKS.setdefault(job.id, asyncio.Lock())
        async with local_lock:
            if _needs_pdf_regen():
                try:
                    async with redis_lock(lock_key, ttl_seconds=180) as acquired:
                        if not acquired:
                            raise HTTPException(status_code=409, detail='PDF 正在生成中，请稍后重试')
                        if _needs_pdf_regen():
                            await run_in_threadpool(generate_report_pdf, report_html, pdf_path)
                            pdf_path.with_suffix('.version').write_text(PDF_GENERATOR_VERSION, encoding='utf-8')
                except HTTPException:
                    raise
                except Exception as exc:
                    log.exception(f'PDF 生成失败: job_id={job.id}')
                    raise HTTPException(status_code=500, detail='PDF 生成失败，请稍后重试') from exc

    if job.report_pdf_path != str(pdf_path):
        job.report_pdf_path = str(pdf_path)
        await db.commit()

    project_id = job.project_id or job.id
    filename = quote(f'report-{project_id}.pdf')
    headers = {'Content-Disposition': f"attachment; filename*=UTF-8''{filename}"}
    return FileResponse(path=pdf_path, media_type='application/pdf', headers=headers)


@router.post('/jobs/{job_id}/cancel', summary='取消报告任务', dependencies=[DependsJwtAuth])
async def cancel_report_job(request: Request, db: CurrentSession, job_id: int) -> ResponseModel:
    user_id = request.user.id
    job = await report_job_crud.get_by_id(db, job_id)
    if not job or job.user_id != user_id:
        raise HTTPException(status_code=404, detail='报告任务不存在')
    if job.status == 'cancelled':
        return response_base.success(data={'id': job.id, 'status': job.status})
    if job.status not in ACTIVE_REPORT_STATUSES:
        raise HTTPException(status_code=409, detail='当前状态的报告任务不能取消')
    if job.status == 'cancelling':
        return response_base.success(data={'id': job.id, 'status': job.status})

    previous_status = job.status
    job.status = 'cancelled' if previous_status == 'pending' else 'cancelling'
    job.error_message = None
    if previous_status == 'pending':
        job.completed_at = timezone.now()
    if job.single_cell_qc is not None:
        job.single_cell_qc.stage = 'cancelled' if previous_status == 'pending' else 'cancelling'
        if previous_status == 'pending':
            job.single_cell_qc.current_sample = None
            job.single_cell_qc.completed_at = job.completed_at
    await db.commit()

    if previous_status == 'pending' and job.task_id:
        try:
            from backend.app.task.celery import celery_app

            await run_in_threadpool(celery_app.control.revoke, job.task_id, terminate=False)
        except Exception as exc:  # The conditional task claim still prevents execution.
            log.warning(f'撤销等待中的报告任务消息失败: job_id={job.id}, error={exc}')
    return response_base.success(data={'id': job.id, 'status': job.status})


@router.delete('/jobs/{job_id}', summary='删除报告任务', dependencies=[DependsJwtAuth])
async def delete_report_job(request: Request, db: CurrentSession, job_id: int) -> ResponseModel:
    user_id = request.user.id
    job = await report_job_crud.get_by_id(db, job_id)
    if not job or job.user_id != user_id:
        raise HTTPException(status_code=404, detail='报告任务不存在')
    if job.status in ACTIVE_REPORT_STATUSES:
        raise HTTPException(status_code=409, detail='运行中的报告任务不能删除')

    output_dir = Path(job.output_dir).resolve() if job.output_dir else None
    allowed_bases = {
        reporting_service.build_output_dir(user_id, job.id).resolve(),
        reporting_service.build_legacy_output_dir(user_id, job.id).resolve(),
    }
    await report_job_crud.delete(db, job)
    await db.commit()

    if output_dir and output_dir in allowed_bases and output_dir.exists():
        await run_in_threadpool(shutil.rmtree, output_dir, True)
    return response_base.success()


@router.post('/jobs/{job_id}/retry', summary='重试报表任务', dependencies=[DependsJwtAuth])
async def retry_report_job(request: Request, db: CurrentSession, job_id: int) -> ResponseModel:
    user_id = request.user.id
    job = await report_job_crud.get_by_id(db, job_id)
    if not job or job.user_id != user_id:
        raise HTTPException(status_code=404, detail='报表任务不存在')
    if job.status in ACTIVE_REPORT_STATUSES:
        raise HTTPException(status_code=400, detail='报表任务正在执行中')

    output_dir = reporting_service.build_output_dir(user_id, job.id)
    output_dir.mkdir(parents=True, exist_ok=True)
    job.status = 'pending'
    job.output_dir = str(output_dir)
    job.report_html_path = None
    job.report_pdf_path = None
    job.error_message = None
    job.completed_at = None
    if job.project_type == 'single_cell_qc':
        config = await single_cell_qc_crud.get_by_job_id(db, job.id)
        if config is not None:
            config.stage = 'pending'
            config.current_sample = None
            config.completed_at = None
            for sample in config.samples:
                if sample.status in {'failed', 'running'}:
                    sample.status = 'pending'
                    sample.error_message = None
                    sample.completed_at = None
    await db.commit()
    await db.refresh(job)

    if job.project_type == 'single_cell_qc':
        from backend.app.reporting.api.v1.single_cell_qc import dispatch_single_cell_job

        await dispatch_single_cell_job(db, job)
    else:
        await dispatch_report_job(db, job)
    return response_base.success(data={'id': job.id, 'status': job.status})


@router.get('/jobs/{job_id}/report/{file_path:path}', summary='获取报表文件', dependencies=[DependsJwtAuth])
async def get_report_file(request: Request, db: CurrentSession, job_id: int, file_path: str) -> FileResponse:
    user_id = request.user.id
    job = await report_job_crud.get_by_id(db, job_id)
    if not job or job.user_id != user_id:
        raise HTTPException(status_code=404, detail='报表任务不存在')
    if not job.output_dir:
        raise HTTPException(status_code=404, detail='报表输出目录不存在')

    if job.project_type == 'single_cell_qc' and file_path.lstrip('/') != 'report.html':
        raise HTTPException(status_code=404, detail='报表文件不存在')

    try:
        target = reporting_service.resolve_report_file(job.output_dir, file_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail='报表文件路径无效') from exc
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail='报表文件不存在')

    if file_path.lstrip('/') == 'report.html' and job.project_type != 'single_cell_qc':
        await run_in_threadpool(
            cleanup_report_output_dir,
            Path(job.output_dir),
            keep_filenames={'report.pdf', 'report.version'},
        )

    media_type, _ = mimetypes.guess_type(str(target))
    headers = {'Content-Disposition': f"inline; filename*=UTF-8''{quote(target.name)}"}
    return FileResponse(path=target, media_type=media_type or 'application/octet-stream', headers=headers)
