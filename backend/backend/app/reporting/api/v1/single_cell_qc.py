from pathlib import Path

import anyio

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy.exc import IntegrityError

from backend.app.projectInfo.service.lims_project_service import LimsProjectService, LimsProjectServiceError
from backend.app.reporting.crud import single_cell_qc_crud
from backend.app.reporting.model import ReportJob, SingleCellQcReport, SingleCellQcSample
from backend.app.reporting.schema import SingleCellQcJobCreate, SingleCellQcSamplesResponse
from backend.app.reporting.service import reporting_service
from backend.app.reporting.single_cell_qc.discovery import FastqDiscoveryError, SingleCellRawDataLocator
from backend.common.response.response_schema import ResponseModel, response_base
from backend.common.security.jwt import DependsJwtAuth
from backend.core.conf import settings
from backend.database.db import CurrentSession
from backend.utils.timezone import timezone

router = APIRouter(prefix='/single-cell')


def rawdata_locator() -> SingleCellRawDataLocator:
    return SingleCellRawDataLocator(settings.SC_QC_RAWDATA_ROOT, settings.SC_QC_YEAR_DIR_GLOB)


def _locate_and_discover_samples(main_project_no: str):
    locator = rawdata_locator()
    project = locator.locate_project(main_project_no)
    return project, locator.discover_samples(project)


@router.get('/projects', summary='搜索单细胞原始数据项目', dependencies=[DependsJwtAuth])
async def list_single_cell_projects(
    keyword: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=20, ge=1, le=100),
) -> ResponseModel:
    items = await anyio.to_thread.run_sync(rawdata_locator().list_projects, keyword, limit)
    return response_base.success(data={'items': items})


@router.get(
    '/projects/{main_project_no}/samples',
    summary='扫描项目样本与 FASTQ 配对',
    dependencies=[DependsJwtAuth],
)
async def scan_single_cell_samples(main_project_no: str) -> ResponseModel:
    try:
        project, samples = await anyio.to_thread.run_sync(_locate_and_discover_samples, main_project_no)
    except FastqDiscoveryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    summary = project.to_public_dict(samples)
    response = SingleCellQcSamplesResponse(**summary, samples=[sample.to_public_dict() for sample in samples])
    return response_base.success(data=response)


@router.get('/report-numbers/{report_no}/available', summary='检查报告编号', dependencies=[DependsJwtAuth])
async def check_report_number(db: CurrentSession, report_no: str) -> ResponseModel:
    return response_base.success(data={'available': not await single_cell_qc_crud.report_no_exists(db, report_no.strip())})


def _build_fastp_parameter_snapshot() -> dict:
    return {
        'qualified_quality_phred': 20,
        'unqualified_percent_limit': 50,
        'n_base_limit': 5,
        'length_required': 15,
        'detect_adapter_for_pe': True,
        'correction': True,
        'trim_poly_g': False,
        'threads': settings.SC_QC_FASTP_THREADS,
    }


async def dispatch_single_cell_job(db: CurrentSession, job: ReportJob) -> None:
    try:
        from backend.app.task.tasks.single_cell_qc import run_single_cell_qc_report

        result = run_single_cell_qc_report.apply_async(
            args=[job.id],
            queue=settings.SC_QC_CELERY_QUEUE,
        )
        job.task_id = result.id
        await db.commit()
    except Exception as exc:
        job.status = 'failed'
        job.error_message = '任务提交失败，请联系管理员'
        await db.commit()
        raise HTTPException(status_code=500, detail='单细胞质控任务提交失败') from exc


@router.post('/jobs', summary='创建单细胞质控报告任务', dependencies=[DependsJwtAuth])
async def create_single_cell_job(
    request: Request,
    db: CurrentSession,
    data: SingleCellQcJobCreate,
) -> ResponseModel:
    try:
        project, discovered = await anyio.to_thread.run_sync(_locate_and_discover_samples, data.main_project_no)
    except FastqDiscoveryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    samples_by_id = {sample.sample_id: sample for sample in discovered}
    missing = [sample_id for sample_id in data.selected_samples if sample_id not in samples_by_id]
    invalid = [sample_id for sample_id in data.selected_samples if sample_id in samples_by_id and not samples_by_id[sample_id].valid]
    if missing:
        raise HTTPException(status_code=400, detail=f'样本不存在：{missing[0]}')
    if invalid:
        raise HTTPException(status_code=400, detail=f'样本 FASTQ 校验未通过：{invalid[0]}')
    selected = [samples_by_id[sample_id] for sample_id in data.selected_samples]

    try:
        lims_snapshot = await LimsProjectService().resolve_cached_main_project(db, data.main_project_no)
    except LimsProjectServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        job = ReportJob(
            user_id=request.user.id,
            project_type='single_cell_qc',
            project_name=data.project_name,
            project_id=data.main_project_no,
            report_date=data.report_date,
            client_org=data.client_org,
            client_name=data.client_name,
            remark=data.remark,
            case_name=None,
            n_case=None,
            control_name=None,
            n_control=None,
            status='pending',
            output_dir='',
        )
        config = SingleCellQcReport(
            report_job_id=0,
            report_no=data.report_no,
            main_project_no=data.main_project_no,
            report_title=data.report_title,
            project_name=data.project_name,
            client_org=data.client_org,
            client_name=data.client_name,
            species=data.species,
            platform=data.platform,
            lims_snapshot=lims_snapshot,
            fastp_parameters=_build_fastp_parameter_snapshot(),
            project_path=str(project.path),
            selected_sample_count=len(selected),
            total_input_size=sum(sample.total_size for sample in selected),
            total_samples=len(selected),
            snapshot_at=timezone.now(),
            template_version=settings.SC_QC_REPORT_TEMPLATE_VERSION,
        )
        config.samples = [
            SingleCellQcSample(
                report_id=0,
                sample_id=sample.sample_id,
                execution_order=index,
                fastq_snapshot=sample.to_snapshot_dict(),
                input_size=sample.total_size,
                pair_count=sample.pair_count,
                r1_read_lengths=list(sample.r1_read_lengths),
                r2_read_lengths=list(sample.r2_read_lengths),
            )
            for index, sample in enumerate(selected)
        ]
        job.single_cell_qc = config
        db.add(job)
        await db.flush()
        output_dir = reporting_service.build_output_dir(job.user_id, job.id)
        job.output_dir = str(output_dir)
        await db.commit()
        await db.refresh(job)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status_code=409, detail='报告编号已存在') from exc
    except Exception:
        await db.rollback()
        raise

    try:
        Path(job.output_dir).mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        job.status = 'failed'
        job.error_message = '任务输出目录创建失败，请联系管理员'
        await db.commit()
        raise HTTPException(status_code=500, detail='任务输出目录创建失败') from exc

    await dispatch_single_cell_job(db, job)
    return response_base.success(data={'id': job.id, 'status': job.status})
