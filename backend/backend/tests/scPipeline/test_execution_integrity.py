import asyncio
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.scPipeline.api.v1 import sc_pipeline as api
from backend.app.scPipeline.model import ScPipeline, ScPipelineStep
from backend.app.scPipeline.service.scanpy_runner import ScanpyPipelineRunner
from backend.app.task.tasks import sc_pipeline_runner as worker
from backend.app.task.tasks import sc_pipeline_recovery as recovery
from backend.app.scPipeline.service.execution_state import LOST_STEP_MESSAGE, fail_step


@pytest.fixture
def database():
    engine = create_engine('sqlite:///:memory:')
    ScPipeline.__table__.create(engine)
    ScPipelineStep.__table__.create(engine)
    with Session(engine, expire_on_commit=False) as session:
        pipeline = ScPipeline(
            user_id=7, name='fixture', status='completed', current_step=3,
            metadata_json={'samples': [{'sample': 'S1', 'path': '/data/S1'}]},
        )
        pipeline.id = 1
        for index, step_type in enumerate(['data_load', 'cell_filter', 'cluster']):
            step = ScPipelineStep(pipeline_id=1, step_index=index, step_type=step_type,
                                  status='completed', result_data={'version': 'old'})
            step.id = index + 1
            pipeline.steps.append(step)
        session.add(pipeline)
        session.commit()
        yield session, pipeline
    engine.dispose()


class AsyncAdapter:
    def __init__(self, session):
        self.session = session
        self.statements = []

    async def execute(self, statement):
        self.statements.append(str(statement))
        return self.session.execute(statement)

    async def commit(self):
        self.session.commit()

    async def rollback(self):
        self.session.rollback()

    async def refresh(self, instance):
        self.session.refresh(instance)


@pytest.mark.anyio
async def test_submission_locks_project_reserves_task_and_invalidates_downstream(database, tmp_path, monkeypatch):
    session, pipeline = database
    root = tmp_path / 'output'
    root.mkdir()
    fake_runner = SimpleNamespace(output_root=root, step_dirs=ScanpyPipelineRunner.step_dirs)
    monkeypatch.setattr(api, 'ScanpyPipelineRunner', lambda *_: fake_runner)
    for name in ['03-Cell_filter', '04-Dimension_reduction_cluster', '.downloads']:
        (root / name).mkdir()
        (root / name / 'result.txt').write_text('old result')
    (root / 'report.html').write_text('old report')
    db = AsyncAdapter(session)
    request = SimpleNamespace(user=SimpleNamespace(id=7))
    queue = Mock()
    def enqueue(*, args, task_id):
        assert pipeline.steps[0].task_id == task_id
        assert pipeline.steps[0].started_at is None
        assert pipeline.steps[0].status == 'queued'
        return SimpleNamespace(id=task_id)
    queue.side_effect = enqueue
    monkeypatch.setattr(api.run_sc_pipeline_step, 'apply_async', queue)

    await api.run_step(request, db, 1, 0, api.StepRunRequest(params={'mt_prefix': 'MT-'}))
    assert any('FOR UPDATE' in statement for statement in db.statements)
    assert pipeline.current_step == 0
    assert [step.status for step in pipeline.steps] == ['queued', 'pending', 'pending']
    assert all(step.result_data is None for step in pipeline.steps[1:])
    assert (root / '04-Dimension_reduction_cluster/result.txt').read_text() == 'old result'
    assert (root / 'report.html').read_text() == 'old report'
    assert not (root / '.history').exists()
    assert (root / '.downloads/result.txt').read_text() == 'old result'
    assert pipeline.steps[0].result_data['version'] == 'old'
    assert pipeline.steps[0].published_at is not None
    with pytest.raises(HTTPException) as duplicate:
        await api.run_step(request, db, 1, 0, api.StepRunRequest(params={}))
    assert duplicate.value.status_code == 409
    assert queue.call_count == 1


@pytest.mark.anyio
async def test_plot_marker_expression_preserves_downstream_report_and_saved_params(database, tmp_path, monkeypatch):
    session, pipeline = database
    for index, step_type in enumerate(['marker_gene', 'cell_annotation', 'report'], start=3):
        step = ScPipelineStep(
            pipeline_id=1,
            step_index=index,
            step_type=step_type,
            status='completed',
            params={'database': 'CellTypist'} if step_type == 'cell_annotation' else {},
            result_data={'files': [{'name': 'report.html', 'path': 'report.html', 'type': 'html'}]},
        )
        step.id = index + 1
        pipeline.steps.append(step)
    session.commit()

    root = tmp_path / 'output'
    root.mkdir()
    (root / 'report.html').write_text('report content')
    fake_runner = SimpleNamespace(output_root=root, step_dirs=ScanpyPipelineRunner.step_dirs)
    monkeypatch.setattr(api, 'ScanpyPipelineRunner', lambda *_: fake_runner)
    monkeypatch.setattr(api.run_sc_pipeline_step, 'apply_async', Mock())

    db = AsyncAdapter(session)
    request = SimpleNamespace(user=SimpleNamespace(id=7))
    await api.run_step(
        request,
        db,
        1,
        4,
        api.StepRunRequest(params={'annotation_action': 'plot_marker_expression', 'gene_expression_genes': ['CD3D']}),
    )

    annotation_step = pipeline.steps[4]
    report_step = pipeline.steps[5]
    assert annotation_step.status == 'queued'
    assert annotation_step.params['database'] == 'CellTypist'
    assert annotation_step.params['annotation_action'] == 'plot_marker_expression'
    assert report_step.status == 'completed'
    assert report_step.result_data is not None
    assert (root / 'report.html').read_text() == 'report content'


def test_list_response_strips_heavy_tables_and_logs_but_keeps_files_and_stats():
    from datetime import datetime
    from backend.app.scPipeline.schema.sc_pipeline import ScPipelineListResponse

    now = datetime.now()
    payload = {
        'id': 1,
        'name': 'demo',
        'species': 'human',
        'current_step': 5,
        'status': 'completed',
        'is_multi_sample': False,
        'created_at': now,
        'updated_at': now,
        'steps': [
            {
                'id': 10,
                'step_index': 3,
                'step_type': 'marker_gene',
                'status': 'completed',
                'result_data': {
                    'message': 'done',
                    'stats': {'marker_count': 5000},
                    'tables': {'top_markers': {'columns': ['Symbol'], 'data': [{'Symbol': 'CD3D'}]}},
                    'images': {'Dotplot': '/img.png'},
                    'files': [{'name': 'all_cluster_marker.xls', 'path': '/file.xls'}],
                    'logs': ['line 1', 'line 2'],
                },
            }
        ],
    }
    parsed = ScPipelineListResponse.model_validate(payload)
    step_result = parsed.steps[0].result_data
    assert step_result == {
        'message': 'done',
        'stats': {'marker_count': 5000},
        'files': [{'name': 'all_cluster_marker.xls', 'path': '/file.xls'}],
    }


@pytest.mark.anyio
async def test_submission_commit_failure_keeps_previous_outputs_and_does_not_publish(database, tmp_path, monkeypatch):
    session, pipeline = database
    root = tmp_path / 'output'
    result = root / '04-Dimension_reduction_cluster/result.txt'
    result.parent.mkdir(parents=True)
    result.write_text('keep')
    monkeypatch.setattr(api, 'ScanpyPipelineRunner', lambda *_: SimpleNamespace(output_root=root, step_dirs=ScanpyPipelineRunner.step_dirs))
    db = AsyncAdapter(session)
    db.commit = AsyncMock(side_effect=RuntimeError('commit failed'))
    queue = Mock()
    monkeypatch.setattr(api.run_sc_pipeline_step, 'apply_async', queue)
    with pytest.raises(RuntimeError, match='commit failed'):
        await api.run_step(SimpleNamespace(user=SimpleNamespace(id=7)), db, 1, 0, api.StepRunRequest(params={}))
    assert result.read_text() == 'keep'
    assert queue.call_count == 0


def test_worker_claims_a_job_once_and_ignores_obsolete_delivery(database, monkeypatch):
    session, pipeline = database
    step = pipeline.steps[0]
    step.status, step.task_id, step.started_at = 'queued', 'expected-job', None
    pipeline.status, pipeline.current_step = 'running', 0
    for following in pipeline.steps[1:]:
        following.status = 'pending'
    session.commit()
    monkeypatch.setattr(worker, 'sync_db_session', lambda: nullcontext(session))
    runner = SimpleNamespace(run_step=Mock(return_value=SimpleNamespace(result_path=None, result_data={})))
    monkeypatch.setattr(worker, 'ScanpyPipelineRunner', lambda *_, **__: runner)
    task = worker.run_sc_pipeline_step
    for task_id, expected in [('obsolete-job', 'skipped'), ('expected-job', 'completed'), ('expected-job', 'skipped')]:
        task.push_request(id=task_id)
        try:
            response = task.run(1, 7, 0, {})
        finally:
            task.pop_request()
        assert response['status'] == expected
    assert runner.run_step.call_count == 1
    assert pipeline.status == 'in_progress'
    assert pipeline.current_step == 1


@pytest.mark.anyio
async def test_download_build_does_not_block_async_requests(database, tmp_path, monkeypatch):
    session, pipeline = database
    monkeypatch.setattr(api.sc_pipeline_crud, 'get_by_id', AsyncMock(return_value=pipeline))
    monkeypatch.setattr(api, 'ScanpyPipelineRunner', lambda *_: SimpleNamespace(output_root=tmp_path))
    import threading
    entered, release = threading.Event(), threading.Event()
    def build(output, archive):
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_bytes(b'zip')
        entered.set()
        assert release.wait(2)
    monkeypatch.setattr(api, '_ensure_pipeline_results_zip', build)
    db = SimpleNamespace(commit=AsyncMock())
    pending = asyncio.create_task(api.download_pipeline_results(SimpleNamespace(user=SimpleNamespace(id=7)), db, 1))
    try:
        assert await asyncio.wait_for(asyncio.to_thread(entered.wait, 1), 1.5)
        assert not pending.done()
    finally:
        release.set()
    await pending
    api.sc_pipeline_crud.get_by_id.assert_awaited_once_with(db, 1)
    db.commit.assert_not_awaited()


def test_history_outputs_are_excluded_from_result_archives(tmp_path):
    (tmp_path / '.history/old').mkdir(parents=True)
    (tmp_path / '.history/old/old.csv').write_text('old')
    (tmp_path / 'current.csv').write_text('current')
    archive = tmp_path / '.downloads/result.zip'
    api._ensure_pipeline_results_zip(tmp_path, archive)
    import zipfile
    with zipfile.ZipFile(archive) as result:
        assert result.namelist() == ['分析结果/current.csv']


@pytest.mark.anyio
@pytest.mark.parametrize('project_status,step_status', [('running', 'pending'), ('in_progress', 'running')])
async def test_running_pipeline_cannot_be_deleted(monkeypatch, project_status, step_status):
    pipeline = SimpleNamespace(user_id=7, status=project_status, steps=[SimpleNamespace(status=step_status, started_at=None)])
    get = AsyncMock(return_value=pipeline)
    delete = AsyncMock()
    cleanup = Mock()
    monkeypatch.setattr(api.sc_pipeline_crud, 'get_by_id', get)
    monkeypatch.setattr(api.sc_pipeline_crud, 'delete', delete)
    monkeypatch.setattr(api, 'cleanup_pipeline_output', cleanup)
    db = object()
    with pytest.raises(HTTPException) as error:
        await api.delete_pipeline(SimpleNamespace(user=SimpleNamespace(id=7)), db, 1)
    assert error.value.status_code == 409
    get.assert_awaited_once_with(db, 1, for_update=True)
    delete.assert_not_awaited()
    cleanup.assert_not_called()


@pytest.mark.anyio
async def test_pipeline_commit_failure_keeps_output(monkeypatch):
    pipeline = SimpleNamespace(id=1, user_id=7, status='completed', steps=[])
    monkeypatch.setattr(api.sc_pipeline_crud, 'get_by_id', AsyncMock(return_value=pipeline))
    monkeypatch.setattr(api.sc_pipeline_crud, 'delete', AsyncMock(side_effect=RuntimeError('commit failed')))
    cleanup = Mock()
    monkeypatch.setattr(api, 'cleanup_pipeline_output', cleanup)
    with pytest.raises(RuntimeError, match='commit failed'):
        await api.delete_pipeline(SimpleNamespace(user=SimpleNamespace(id=7)), object(), 1)
    cleanup.assert_not_called()


def test_fail_step_preserves_existing_result_data_and_appends_error_log(database):
    session, pipeline = database
    step = pipeline.steps[0]
    step.status = 'running'
    step.task_id = 'task-err'
    step.result_data = {
        'images': {'UMAP-all': '/umap.png'},
        'tables': {'annotation_mapping': {'columns': ['Cluster'], 'data': []}},
    }
    session.commit()

    res = fail_step(
        session,
        pipeline,
        step,
        'task-err',
        'Dotplot 失败',
        ['[2026-10-30 10:00:00] step started'],
    )
    assert res['status'] == 'error'
    assert step.result_data['images'] == {'UMAP-all': '/umap.png'}
    assert 'annotation_mapping' in step.result_data['tables']
    assert step.result_data['logs'][0] == '[2026-10-30 10:00:00] step started'
    assert 'Dotplot 失败' in step.result_data['logs'][-1]


def test_recovery_preserves_existing_result_data(database, monkeypatch):
    session, pipeline = database
    step = pipeline.steps[0]
    step.status = 'running'
    step.task_id = 'lost-task'
    from datetime import datetime
    step.started_at = datetime.now()
    step.result_data = {
        'images': {'UMAP-all': '/umap.png'},
        'logs': ['[2026-10-30 10:00:00] step started'],
    }
    session.commit()

    monkeypatch.setattr(recovery, 'task_is_lost', lambda *_: True)
    assert recovery.recover_step(session, pipeline, step) == 'failed'
    assert step.status == 'error'
    assert step.result_data['images'] == {'UMAP-all': '/umap.png'}
    assert LOST_STEP_MESSAGE in step.result_data['logs'][-1]


def test_plot_marker_expression_before_annotation_keeps_step_pending(database, monkeypatch):
    session, pipeline = database
    step = ScPipelineStep(pipeline_id=1, step_index=4, step_type='cell_annotation', status='queued', task_id='plot-job',
                          params={'annotation_action': 'plot_marker_expression'})
    step.id = 5
    pipeline.steps.append(step)
    pipeline.status = 'running'
    pipeline.current_step = 4
    session.commit()

    monkeypatch.setattr(worker, 'sync_db_session', lambda: nullcontext(session))
    runner = SimpleNamespace(
        run_step=Mock(
            return_value=SimpleNamespace(
                result_path=None,
                result_data={
                    'annotation_completed': False,
                    'images': {'Gene expression Dotplot': '/dotplot.png'},
                    'logs': ['dotplot ok'],
                },
            )
        )
    )
    monkeypatch.setattr(worker, 'ScanpyPipelineRunner', lambda *_, **__: runner)
    task = worker.run_sc_pipeline_step
    task.push_request(id='plot-job')
    try:
        response = task.run(1, 7, 4, {'annotation_action': 'plot_marker_expression'})
    finally:
        task.pop_request()

    assert response['status'] == 'pending'
    assert step.status == 'pending'
    assert step.completed_at is None
    assert step.result_data['images'] == {'Gene expression Dotplot': '/dotplot.png'}
    assert pipeline.current_step == 4
