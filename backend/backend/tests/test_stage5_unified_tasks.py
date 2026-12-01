from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone as dt_timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from backend.app.admin.api.v1.sys.unified_task import (
    _resolve_target_user_id,
    get_unified_task_summary,
    get_unified_tasks,
)
from backend.app.admin.service.unified_task_service import (
    UnifiedTaskService,
    _derive_pipeline_status,
    _normalize_utc_naive,
)
from backend.app.cloudTools.model.analysis_task import AnalysisTask
from backend.app.reporting.model.report_job import ReportJob
from backend.app.reporting.model.single_cell_qc import SingleCellQcReport
from backend.app.scPipeline.model.sc_pipeline import ScPipeline
from backend.app.scPipeline.model.sc_pipeline_step import ScPipelineStep
from backend.common.exception import errors
from backend.utils.timezone import timezone


class _AsyncSessionAdapter:
    """用标准库 sqlite3 同步 Session 包装 AsyncSession.execute，执行真实 SQL 查询。"""

    def __init__(self, sync_session: Session) -> None:
        self._sync = sync_session

    async def execute(self, stmt, *args, **kwargs):
        return self._sync.execute(stmt, *args, **kwargs)


def _create_seeded_db():
    engine = create_engine('sqlite:///:memory:')
    tables = [
        AnalysisTask.__table__,
        ScPipeline.__table__,
        ScPipelineStep.__table__,
        ReportJob.__table__,
        SingleCellQcReport.__table__,
    ]
    for table in tables:
        table.create(engine, checkfirst=True)

    session_factory = sessionmaker(engine, expire_on_commit=False)
    now_local = timezone.now()
    now_utc_naive = datetime.now(dt_timezone.utc).replace(tzinfo=None)

    with session_factory() as db:
        # User 1: Cloud tool running task (created 10 min ago UTC)
        t1 = AnalysisTask(
            user_id=1,
            tool_id=101,
            status='running',
            task_name='UMAP 绘图任务',
            tool_name='Seurat UMAP',
            progress=65,
            created_at=now_utc_naive - timedelta(minutes=10),
            started_at=now_utc_naive - timedelta(minutes=9),
        )
        # User 1: Cloud tool completed task (1 hour ago)
        t2 = AnalysisTask(
            user_id=1,
            tool_id=102,
            status='completed',
            task_name=None,
            tool_name='PCA Analysis',
            progress=100,
            created_at=now_utc_naive - timedelta(hours=2),
            completed_at=now_utc_naive - timedelta(hours=1),
        )
        # User 2: Other user's task (must be isolated for non-superuser mine scope)
        t_other = AnalysisTask(
            user_id=2,
            tool_id=103,
            status='failed',
            task_name='他人隐私任务',
            tool_name='DESeq2',
            progress=20,
            error_message='boom',
            created_at=now_utc_naive - timedelta(minutes=5),
        )
        t1.id = 1
        t2.id = 2
        t_other.id = 3
        db.add_all([t1, t2, t_other])
        db.flush()

        # User 1: scPipeline with step 2 queued
        p1 = ScPipeline(
            user_id=1,
            name='小鼠肺组织单细胞分析',
            species='mouse',
            current_step=1,
            status='in_progress',
            created_at=datetime.now() - timedelta(hours=3),
            updated_at=datetime.now() - timedelta(minutes=3),
        )
        # User 1: scPipeline with step error
        p2 = ScPipeline(
            user_id=1,
            name='肿瘤微环境分析',
            species='human',
            current_step=2,
            status='error',
            created_at=datetime.now() - timedelta(hours=5),
            updated_at=datetime.now() - timedelta(minutes=30),
        )
        p1.id = 10
        p2.id = 11
        db.add_all([p1, p2])
        db.flush()

        steps = [
            ScPipelineStep(
                pipeline_id=p1.id,
                pipeline=p1,
                step_index=0,
                step_type='data_load',
                status='completed',
                completed_at=datetime.now() - timedelta(minutes=20),
            ),
            ScPipelineStep(
                pipeline_id=p1.id,
                pipeline=p1,
                step_index=1,
                step_type='cell_filter',
                status='queued',
                queued_at=datetime.now() - timedelta(minutes=2),
            ),
            ScPipelineStep(
                pipeline_id=p1.id,
                pipeline=p1,
                step_index=2,
                step_type='cluster',
                status='pending',
            ),
            ScPipelineStep(
                pipeline_id=p2.id,
                pipeline=p2,
                step_index=0,
                step_type='data_load',
                status='completed',
            ),
            ScPipelineStep(
                pipeline_id=p2.id,
                pipeline=p2,
                step_index=1,
                step_type='cell_filter',
                status='error',
                error_message='细胞过滤后剩余 0 个细胞',
            ),
        ]
        for idx, step in enumerate(steps, start=100):
            step.id = idx
        db.add_all(steps)

        # User 1: Single-cell QC report running (3/4 samples)
        r1 = ReportJob(
            user_id=1,
            project_type='single_cell_qc',
            project_name='21例脑膜瘤单细胞质控',
            project_id='PRJ-QC-001',
            client_org='测试医院',
            client_name='张三',
            report_date=date.today(),
            status='running',
        )
        # User 1: Normal omics report completed
        r2 = ReportJob(
            user_id=1,
            project_type='rna',
            project_name='小鼠转录组结题报告',
            project_id='PRJ-RNA-002',
            client_org='测试研究所',
            client_name='李四',
            report_date=date.today(),
            status='completed',
            completed_at=now_local - timedelta(minutes=15),
        )
        r1.id = 20
        r2.id = 21
        db.add_all([r1, r2])
        db.flush()

        qc1 = SingleCellQcReport(
            report_job_id=r1.id,
            report_job=r1,
            report_no='SCQC-2026-001',
            main_project_no='PRJ-QC',
            report_title='21例脑膜瘤单细胞质控报告',
            project_name='21例脑膜瘤单细胞质控',
            client_org='测试医院',
            client_name='张三',
            species='human',
            platform='10x',
            project_path='/data/raw/PRJ-QC',
            selected_sample_count=4,
            total_input_size=1024,
            stage='fastp',
            current_sample='S4',
            completed_samples=3,
            total_samples=4,
            snapshot_at=now_local - timedelta(minutes=25),
            template_version='v1',
        )
        qc1.id = 30
        db.add(qc1)
        db.commit()

    return engine, session_factory


def test_unified_task_aggregation_isolation_and_filters():
    async def run():
        engine, session_factory = _create_seeded_db()
        try:
            with session_factory() as sync_db:
                db = _AsyncSessionAdapter(sync_db)
                # 1. Default user 1 view aggregates all 3 domains and excludes user 2
                res = await UnifiedTaskService.list_unified_tasks(db, user_id=1)
                assert res.total == 6
                assert all(item.owner_id == 1 for item in res.items)
                assert res.summary.total_count == 6
                assert res.summary.active_count == 3  # t1(running), p1(queued), r1(running)
                assert res.summary.running_count == 2  # t1, r1
                assert res.summary.queued_count == 1  # p1
                assert res.summary.completed_count == 2  # t2, r2
                assert res.summary.failed_count == 1  # p2
                assert res.summary.active_by_domain == {
                    'cloud_tool': 1,
                    'sc_pipeline': 1,
                    'report': 1,
                }

                # Check derived fields per domain
                by_key = {item.task_key: item for item in res.items}
                sc_queued = next(i for i in res.items if i.domain == 'sc_pipeline' and i.status == 'queued')
                assert sc_queued.progress == 33
                assert '细胞过滤' in (sc_queued.subtitle or '')
                assert '1/3 步' in (sc_queued.subtitle or '')

                sc_failed = next(i for i in res.items if i.domain == 'sc_pipeline' and i.status == 'failed')
                assert sc_failed.error_message == '细胞过滤后剩余 0 个细胞'

                qc_running = next(i for i in res.items if i.domain == 'report' and i.status == 'running')
                assert qc_running.progress == 75
                assert '3/4 样本' in (qc_running.subtitle or '')
                assert qc_running.meta['report_no'] == 'SCQC-2026-001'

                # 2. Domain filter keeps summary unfiltered
                only_reports = await UnifiedTaskService.list_unified_tasks(db, user_id=1, domain='report')
                assert only_reports.total == 2
                assert all(i.domain == 'report' for i in only_reports.items)
                assert only_reports.summary.total_count == 6
                assert only_reports.summary.active_count == 3

                # 3. status_group='active' filter
                active_only = await UnifiedTaskService.list_unified_tasks(db, user_id=1, status_group='active')
                assert active_only.total == 3
                assert {i.status for i in active_only.items} == {'running', 'queued'}

                # 4. keyword filter matches meta/title/subtitle
                kw_res = await UnifiedTaskService.list_unified_tasks(db, user_id=1, keyword='SCQC-2026-001')
                assert kw_res.total == 1
                assert kw_res.items[0].domain == 'report'

                # 5. active_first=True puts all active tasks ahead of completed/failed
                top_active = await UnifiedTaskService.list_unified_tasks(db, user_id=1, active_first=True)
                statuses = [i.status for i in top_active.items]
                assert set(statuses[:3]) <= {'running', 'queued', 'pending', 'cancelling'}
                assert set(statuses[3:]) <= {'completed', 'failed', 'cancelled', 'paused'}

                # 6. Pagination works accurately
                page2 = await UnifiedTaskService.list_unified_tasks(db, user_id=1, page=2, page_size=2)
                assert page2.total == 6
                assert len(page2.items) == 2

                # 7. Summary endpoint helper matches full aggregation
                summary = await UnifiedTaskService.get_summary(db, user_id=1)
                assert summary == res.summary

                # 8. Admin scope (user_id=None) sees user 2's task as well
                all_users = await UnifiedTaskService.list_unified_tasks(db, user_id=None)
                assert all_users.total == 7
                assert any(i.owner_id == 2 and i.title == '他人隐私任务' for i in all_users.items)
                assert len(by_key) == 6
        finally:
            engine.dispose()

    asyncio.run(run())


def test_unified_task_scope_permission_guard():
    regular_req = SimpleNamespace(user=SimpleNamespace(id=7, is_superuser=False))
    admin_req = SimpleNamespace(user=SimpleNamespace(id=1, is_superuser=True))

    assert _resolve_target_user_id(regular_req, 'mine') == 7
    assert _resolve_target_user_id(admin_req, 'mine') == 1
    assert _resolve_target_user_id(admin_req, 'all') is None

    with pytest.raises(errors.ForbiddenError, match='仅管理员'):
        _resolve_target_user_id(regular_req, 'all')


def test_unified_task_api_handlers_and_route_registration():
    from backend.app.admin.api.v1.sys import router as sys_router

    paths = {route.path for route in sys_router.routes}
    assert '/sys/tasks/unified' in paths
    assert '/sys/tasks/unified/summary' in paths

    async def run():
        engine, session_factory = _create_seeded_db()
        try:
            with session_factory() as sync_db:
                db = _AsyncSessionAdapter(sync_db)
                req = SimpleNamespace(user=SimpleNamespace(id=1, is_superuser=False))
                list_resp = await get_unified_tasks(
                    request=req,
                    db=db,
                    domain=None,
                    status=None,
                    status_group='all',
                    keyword=None,
                    active_first=True,
                    scope='mine',
                    page=1,
                    page_size=10,
                )
                assert list_resp.code == 200
                assert list_resp.data.total == 6

                summary_resp = await get_unified_task_summary(request=req, db=db, scope='mine')
                assert summary_resp.code == 200
                assert summary_resp.data.active_count == 3
        finally:
            engine.dispose()

    asyncio.run(run())


def test_normalize_utc_naive_and_pipeline_status_helpers():
    utc_dt = datetime(2026, 11, 30, 2, 0, 0)
    normalized = _normalize_utc_naive(utc_dt)
    assert normalized is not None
    assert normalized.tzinfo is not None
    assert normalized.astimezone(dt_timezone.utc).hour == 2

    status, err = _derive_pipeline_status('created', [{'status': 'completed'}, {'status': 'pending'}])
    assert status == 'paused'
    assert err is None

    status_done, _ = _derive_pipeline_status('in_progress', [{'status': 'completed'}, {'status': 'skipped'}])
    assert status_done == 'completed'
