from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone as dt_timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.admin.schema.unified_task import (
    UnifiedTaskDomain,
    UnifiedTaskItem,
    UnifiedTaskListResponse,
    UnifiedTaskStatus,
    UnifiedTaskStatusGroup,
    UnifiedTaskSummary,
)
from backend.app.cloudTools.model import AnalysisTask
from backend.app.reporting.model import ReportJob, SingleCellQcReport
from backend.app.scPipeline.model import ScPipeline, ScPipelineStep
from backend.utils.timezone import timezone

ACTIVE_STATUSES: frozenset[UnifiedTaskStatus] = frozenset({'pending', 'queued', 'running', 'cancelling'})
RUNNING_STATUSES: frozenset[UnifiedTaskStatus] = frozenset({'running', 'cancelling'})
QUEUED_STATUSES: frozenset[UnifiedTaskStatus] = frozenset({'pending', 'queued'})

SC_STEP_LABELS: dict[str, str] = {
    'data_load': '数据导入',
    'cell_filter': '细胞过滤',
    'cluster': '降维聚类',
    'marker_gene': 'Marker Gene',
    'cell_annotation': '细胞注释',
    'report': '报告生成',
}

REPORT_TYPE_LABELS: dict[str, str] = {
    'single_cell_qc': '单细胞质控报告',
    'scrna': '单细胞转录组报告',
    'rna': '普通转录组报告',
    'rnaseq': '普通转录组报告',
    'proteomics': '蛋白组报告',
    'metabolomics': '代谢组报告',
}

SC_QC_STAGE_LABELS: dict[str, str] = {
    'pending': '待开始',
    'running': '执行中',
    'fastp': '质控过滤中',
    'aggregating': '统计汇总中',
    'rendering': '报告渲染中',
    'completed': '已完成',
    'failed': '执行失败',
    'cancelled': '已取消',
}

# 每个业务域单次聚合最多读取的轻量投影行数，防止极端历史数据膨胀拖慢接口
MAX_ROWS_PER_DOMAIN = 500


def _normalize_utc_naive(value: datetime | None) -> datetime | None:
    """将 naive UTC 时间（如 AnalysisTask）转换为系统时区感知时间。"""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=dt_timezone.utc)
    return value.astimezone(timezone.tz_info)


def _normalize_local(value: datetime | None) -> datetime | None:
    """将本地 naive 或带时区的时间统一转换为系统时区感知时间。"""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.tz_info)
    return value.astimezone(timezone.tz_info)


def _sort_timestamp(value: datetime | None) -> float:
    if value is None:
        return 0.0
    return value.timestamp()


def _normalize_simple_status(raw: str | None) -> UnifiedTaskStatus:
    key = (raw or '').strip().lower()
    if key in {'running', 'in_progress'}:
        return 'running'
    if key == 'queued':
        return 'queued'
    if key == 'cancelling':
        return 'cancelling'
    if key in {'completed', 'success'}:
        return 'completed'
    if key in {'failed', 'error'}:
        return 'failed'
    if key in {'cancelled', 'canceled'}:
        return 'cancelled'
    if key == 'paused':
        return 'paused'
    return 'pending'


def _derive_pipeline_status(
    pipeline_status: str | None,
    steps: list[dict[str, Any]],
) -> tuple[UnifiedTaskStatus, str | None]:
    raw_pipeline = (pipeline_status or '').strip().lower()
    step_statuses = [(s.get('status') or '').strip().lower() for s in steps]
    first_error = next(
        (s.get('error_message') for s in steps if (s.get('status') or '').lower() in {'error', 'failed'} and s.get('error_message')),
        None,
    )

    if any(st == 'running' for st in step_statuses):
        return 'running', first_error
    if raw_pipeline == 'queued' or any(st == 'queued' for st in step_statuses):
        return 'queued', first_error
    if any(st in {'error', 'failed'} for st in step_statuses):
        return 'failed', first_error
    if step_statuses and all(st in {'completed', 'skipped'} for st in step_statuses):
        return 'completed', None
    if raw_pipeline in {'running', 'in_progress'}:
        return 'running', first_error
    if raw_pipeline in {'error', 'failed'}:
        return 'failed', first_error
    if raw_pipeline == 'paused':
        return 'paused', first_error
    if any(st == 'completed' for st in step_statuses):
        return 'paused', first_error
    return 'pending', first_error


class UnifiedTaskService:
    """跨云工具、单细胞流程和报告生成的轻量只读任务聚合服务。"""

    @staticmethod
    async def _load_cloud_tool_tasks(
        db: AsyncSession,
        user_id: int | None,
    ) -> list[UnifiedTaskItem]:
        stmt = (
            select(
                AnalysisTask.id,
                AnalysisTask.user_id,
                AnalysisTask.tool_id,
                AnalysisTask.status,
                AnalysisTask.task_name,
                AnalysisTask.tool_name,
                AnalysisTask.progress,
                AnalysisTask.error_message,
                AnalysisTask.created_at,
                AnalysisTask.started_at,
                AnalysisTask.completed_at,
                AnalysisTask.updated_time,
            )
            .order_by(AnalysisTask.id.desc())
            .limit(MAX_ROWS_PER_DOMAIN)
        )
        if user_id is not None:
            stmt = stmt.where(AnalysisTask.user_id == user_id)

        rows = (await db.execute(stmt)).all()
        items: list[UnifiedTaskItem] = []
        for row in rows:
            status = _normalize_simple_status(row.status)
            created_at = _normalize_utc_naive(row.created_at)
            started_at = _normalize_utc_naive(row.started_at)
            completed_at = _normalize_utc_naive(row.completed_at)
            updated_at = (
                _normalize_local(row.updated_time)
                or completed_at
                or started_at
                or created_at
            )
            title = (row.task_name or '').strip() or (row.tool_name or '').strip() or f'云工具任务 #{row.id}'
            subtitle = row.tool_name if row.task_name and row.tool_name and row.task_name != row.tool_name else None
            progress = int(row.progress) if row.progress is not None else (100 if status == 'completed' else 0)
            items.append(
                UnifiedTaskItem(
                    task_key=f'cloud_tool:{row.id}',
                    id=int(row.id),
                    owner_id=int(row.user_id),
                    domain='cloud_tool',
                    title=title,
                    subtitle=subtitle,
                    status=status,
                    raw_status=str(row.status or 'pending'),
                    progress=max(0, min(100, progress)),
                    error_message=row.error_message,
                    created_at=created_at,
                    updated_at=updated_at,
                    completed_at=completed_at,
                    meta={
                        'tool_id': int(row.tool_id),
                        'tool_name': row.tool_name,
                    },
                )
            )
        return items

    @staticmethod
    async def _load_sc_pipeline_tasks(
        db: AsyncSession,
        user_id: int | None,
    ) -> list[UnifiedTaskItem]:
        pipeline_stmt = (
            select(
                ScPipeline.id,
                ScPipeline.user_id,
                ScPipeline.name,
                ScPipeline.species,
                ScPipeline.current_step,
                ScPipeline.status,
                ScPipeline.created_at,
                ScPipeline.updated_at,
                ScPipeline.updated_time,
            )
            .order_by(ScPipeline.updated_at.desc(), ScPipeline.id.desc())
            .limit(MAX_ROWS_PER_DOMAIN)
        )
        if user_id is not None:
            pipeline_stmt = pipeline_stmt.where(ScPipeline.user_id == user_id)

        pipeline_rows = (await db.execute(pipeline_stmt)).all()
        if not pipeline_rows:
            return []

        pipeline_ids = [int(row.id) for row in pipeline_rows]
        step_stmt = (
            select(
                ScPipelineStep.pipeline_id,
                ScPipelineStep.step_index,
                ScPipelineStep.step_type,
                ScPipelineStep.status,
                ScPipelineStep.error_message,
                ScPipelineStep.completed_at,
                ScPipelineStep.started_at,
                ScPipelineStep.queued_at,
            )
            .where(ScPipelineStep.pipeline_id.in_(pipeline_ids))
            .order_by(ScPipelineStep.pipeline_id.asc(), ScPipelineStep.step_index.asc())
        )
        step_rows = (await db.execute(step_stmt)).all()
        steps_by_pipeline: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for step in step_rows:
            steps_by_pipeline[int(step.pipeline_id)].append(
                {
                    'step_index': int(step.step_index),
                    'step_type': str(step.step_type or ''),
                    'status': str(step.status or 'pending'),
                    'error_message': step.error_message,
                    'completed_at': step.completed_at,
                    'started_at': step.started_at,
                    'queued_at': step.queued_at,
                }
            )

        items: list[UnifiedTaskItem] = []
        for row in pipeline_rows:
            pid = int(row.id)
            steps = steps_by_pipeline.get(pid, [])
            total_steps = len(steps)
            completed_steps = sum(
                1 for step in steps if step['status'].lower() in {'completed', 'skipped'}
            )
            status, error_message = _derive_pipeline_status(row.status, steps)
            progress = round((completed_steps / total_steps) * 100) if total_steps > 0 else 0

            # 定位当前活跃/关注步骤用于副标题展示
            active_step = next(
                (s for s in steps if s['status'].lower() in {'running', 'queued', 'error', 'failed'}),
                None,
            )
            if active_step is None and steps:
                idx = max(0, min(int(row.current_step or 0), total_steps - 1))
                active_step = steps[idx]

            step_type = active_step['step_type'] if active_step else ''
            step_label = SC_STEP_LABELS.get(step_type, step_type) if step_type else '未开始'
            subtitle_parts = [step_label]
            if total_steps > 0:
                subtitle_parts.append(f'{completed_steps}/{total_steps} 步')
            if row.species:
                subtitle_parts.append(str(row.species))

            step_timestamps = [
                _normalize_local(ts)
                for s in steps
                for ts in (s['completed_at'], s['started_at'], s['queued_at'])
                if ts is not None
            ]
            created_at = _normalize_local(row.created_at)
            base_updated = _normalize_local(row.updated_at) or _normalize_local(row.updated_time) or created_at
            candidate_times = [t for t in [base_updated, *step_timestamps] if t is not None]
            updated_at = max(candidate_times) if candidate_times else created_at

            completed_at: datetime | None = None
            if status == 'completed':
                completed_candidates = [
                    _normalize_local(s['completed_at']) for s in steps if s['completed_at'] is not None
                ]
                completed_at = max(completed_candidates) if completed_candidates else updated_at

            items.append(
                UnifiedTaskItem(
                    task_key=f'sc_pipeline:{pid}',
                    id=pid,
                    owner_id=int(row.user_id),
                    domain='sc_pipeline',
                    title=str(row.name or f'单细胞流程 #{pid}'),
                    subtitle=' · '.join(subtitle_parts),
                    status=status,
                    raw_status=str(row.status or 'created'),
                    progress=max(0, min(100, progress)),
                    error_message=error_message,
                    created_at=created_at,
                    updated_at=updated_at,
                    completed_at=completed_at,
                    meta={
                        'current_step': int(row.current_step or 0),
                        'current_step_type': step_type or None,
                        'completed_steps': completed_steps,
                        'total_steps': total_steps,
                        'species': row.species,
                    },
                )
            )
        return items

    @staticmethod
    async def _load_report_tasks(
        db: AsyncSession,
        user_id: int | None,
    ) -> list[UnifiedTaskItem]:
        stmt = (
            select(
                ReportJob.id,
                ReportJob.user_id,
                ReportJob.project_type,
                ReportJob.project_name,
                ReportJob.project_id,
                ReportJob.status,
                ReportJob.error_message,
                ReportJob.created_time,
                ReportJob.updated_time,
                ReportJob.completed_at,
                SingleCellQcReport.report_no,
                SingleCellQcReport.stage,
                SingleCellQcReport.completed_samples,
                SingleCellQcReport.total_samples,
                SingleCellQcReport.current_sample,
            )
            .outerjoin(SingleCellQcReport, SingleCellQcReport.report_job_id == ReportJob.id)
            .order_by(ReportJob.id.desc())
            .limit(MAX_ROWS_PER_DOMAIN)
        )
        if user_id is not None:
            stmt = stmt.where(ReportJob.user_id == user_id)

        rows = (await db.execute(stmt)).all()
        items: list[UnifiedTaskItem] = []
        for row in rows:
            status = _normalize_simple_status(row.status)
            project_type = str(row.project_type or '')
            type_label = REPORT_TYPE_LABELS.get(project_type, project_type or '分析报告')
            title = (row.project_name or '').strip() or (row.project_id or '').strip() or f'报告任务 #{row.id}'

            subtitle_parts = [type_label]
            progress: int | None = None
            if status == 'completed':
                progress = 100
            elif status == 'pending':
                progress = 0

            if project_type == 'single_cell_qc' and row.total_samples:
                total_samples = int(row.total_samples or 0)
                completed_samples = int(row.completed_samples or 0)
                stage_label = SC_QC_STAGE_LABELS.get(str(row.stage or ''), str(row.stage or ''))
                if stage_label:
                    subtitle_parts.append(stage_label)
                subtitle_parts.append(f'{completed_samples}/{total_samples} 样本')
                if status in {'running', 'cancelling'} and total_samples > 0:
                    progress = min(99, round((completed_samples / total_samples) * 100))
                elif status != 'completed' and total_samples > 0:
                    progress = round((completed_samples / total_samples) * 100)
            elif row.project_id and row.project_id != title:
                subtitle_parts.append(str(row.project_id))

            created_at = _normalize_local(row.created_time)
            completed_at = _normalize_local(row.completed_at)
            updated_at = _normalize_local(row.updated_time) or completed_at or created_at

            items.append(
                UnifiedTaskItem(
                    task_key=f'report:{row.id}',
                    id=int(row.id),
                    owner_id=int(row.user_id),
                    domain='report',
                    title=title,
                    subtitle=' · '.join(subtitle_parts),
                    status=status,
                    raw_status=str(row.status or 'pending'),
                    progress=progress,
                    error_message=row.error_message,
                    created_at=created_at,
                    updated_at=updated_at,
                    completed_at=completed_at,
                    meta={
                        'project_type': project_type,
                        'project_id': row.project_id,
                        'report_no': row.report_no,
                        'stage': row.stage,
                        'current_sample': row.current_sample,
                        'completed_samples': row.completed_samples,
                        'total_samples': row.total_samples,
                    },
                )
            )
        return items

    @staticmethod
    def build_summary(items: list[UnifiedTaskItem]) -> UnifiedTaskSummary:
        active_by_domain = {'cloud_tool': 0, 'sc_pipeline': 0, 'report': 0}
        total_by_domain = {'cloud_tool': 0, 'sc_pipeline': 0, 'report': 0}
        active_count = 0
        running_count = 0
        queued_count = 0
        completed_count = 0
        failed_count = 0

        for item in items:
            total_by_domain[item.domain] = total_by_domain.get(item.domain, 0) + 1
            if item.status in ACTIVE_STATUSES:
                active_count += 1
                active_by_domain[item.domain] = active_by_domain.get(item.domain, 0) + 1
            if item.status in RUNNING_STATUSES:
                running_count += 1
            if item.status in QUEUED_STATUSES:
                queued_count += 1
            if item.status == 'completed':
                completed_count += 1
            if item.status == 'failed':
                failed_count += 1

        return UnifiedTaskSummary(
            total_count=len(items),
            active_count=active_count,
            running_count=running_count,
            queued_count=queued_count,
            completed_count=completed_count,
            failed_count=failed_count,
            active_by_domain=active_by_domain,
            total_by_domain=total_by_domain,
        )

    @classmethod
    async def list_unified_tasks(
        cls,
        db: AsyncSession,
        *,
        user_id: int | None,
        domain: UnifiedTaskDomain | None = None,
        status: UnifiedTaskStatus | None = None,
        status_group: UnifiedTaskStatusGroup = 'all',
        keyword: str | None = None,
        active_first: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> UnifiedTaskListResponse:
        cloud_items = await cls._load_cloud_tool_tasks(db, user_id)
        sc_items = await cls._load_sc_pipeline_tasks(db, user_id)
        report_items = await cls._load_report_tasks(db, user_id)
        all_items = [*cloud_items, *sc_items, *report_items]
        summary = cls.build_summary(all_items)

        filtered = all_items
        if domain is not None:
            filtered = [item for item in filtered if item.domain == domain]
        if status is not None:
            filtered = [item for item in filtered if item.status == status]
        elif status_group == 'active':
            filtered = [item for item in filtered if item.status in ACTIVE_STATUSES]
        elif status_group == 'completed':
            filtered = [item for item in filtered if item.status == 'completed']
        elif status_group == 'failed':
            filtered = [item for item in filtered if item.status == 'failed']

        normalized_kw = (keyword or '').strip().lower()
        if normalized_kw:
            filtered = [
                item
                for item in filtered
                if normalized_kw in item.title.lower()
                or (item.subtitle and normalized_kw in item.subtitle.lower())
                or normalized_kw in str(item.id)
                or any(
                    normalized_kw in str(v).lower()
                    for v in item.meta.values()
                    if v is not None
                )
            ]

        def _sort_key(item: UnifiedTaskItem) -> tuple[int, float, int]:
            active_rank = 1 if (active_first and item.status in ACTIVE_STATUSES) else 0
            ts = _sort_timestamp(item.updated_at or item.created_at)
            return (active_rank, ts, item.id)

        filtered.sort(key=_sort_key, reverse=True)

        safe_page = max(1, page)
        safe_size = max(1, min(page_size, 100))
        start = (safe_page - 1) * safe_size
        paged = filtered[start : start + safe_size]

        return UnifiedTaskListResponse(
            items=paged,
            total=len(filtered),
            page=safe_page,
            page_size=safe_size,
            summary=summary,
        )

    @classmethod
    async def get_summary(
        cls,
        db: AsyncSession,
        *,
        user_id: int | None,
    ) -> UnifiedTaskSummary:
        cloud_items = await cls._load_cloud_tool_tasks(db, user_id)
        sc_items = await cls._load_sc_pipeline_tasks(db, user_id)
        report_items = await cls._load_report_tasks(db, user_id)
        return cls.build_summary([*cloud_items, *sc_items, *report_items])


unified_task_service = UnifiedTaskService()
