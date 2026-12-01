from contextlib import nullcontext
from datetime import datetime, timedelta
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import Column, DateTime, Integer, MetaData, String, Table, create_engine, inspect, text
from sqlalchemy.orm import Session

from backend.app.scPipeline.model import ScPipeline, ScPipelineStep
from backend.app.scPipeline.service import execution_state as state
from backend.app.task.tasks import sc_pipeline_recovery as recovery
from backend.app.task.tasks import sc_pipeline_runner as worker


@pytest.fixture
def database(tmp_path):
    engine = create_engine(f'sqlite:///{tmp_path / "state.sqlite"}')
    ScPipeline.__table__.create(engine)
    ScPipelineStep.__table__.create(engine)
    with Session(engine, expire_on_commit=False) as db:
        pipeline = ScPipeline(user_id=7, name='fixture', status='running', metadata_json={'output_version': 'old'})
        pipeline.id = 1
        step = ScPipelineStep(
            pipeline_id=1, step_index=0, step_type='data_load', status='queued', task_id='current',
            queued_at=datetime.now(), params={'sample_names': ['sample']}, result_version='old',
            result_data={'files': [{'name': 'old.csv'}]},
        )
        step.id = 2
        pipeline.steps.append(step)
        db.add(pipeline)
        db.commit()
        yield db, pipeline, step
    engine.dispose()


def result(data=None):
    return SimpleNamespace(result_path='new.h5ad', result_data=data or {'stats': {'cells': 4}})


def test_claim_and_publish_are_conditional(database):
    db, pipeline, step = database
    assert not state.claim_step(db, step, 'obsolete', 'worker')
    assert state.claim_step(db, step, 'current', 'worker')
    assert not state.claim_step(db, step, 'current', 'worker')
    assert step.status == 'running'
    assert step.started_at is not None
    assert step.worker_hostname == 'worker'
    assert db.execute(state.published_statement(step.id, 'current')).rowcount == 0


def test_finish_publishes_the_version_in_the_same_transition(database):
    db, pipeline, step = database
    state.claim_step(db, step, 'current', 'worker')
    assert state.finish_step(db, pipeline, step, 'current', result(), result_version='new')['status'] == 'completed'
    assert step.result_version == 'new'
    assert pipeline.metadata_json['output_version'] == 'new'
    assert pipeline.status == 'completed'
    assert pipeline.current_step == 1


def test_recovery_stale_snapshot_cannot_override_completed_result(database):
    db, pipeline, step = database
    state.claim_step(db, step, 'current', 'worker')
    with Session(db.get_bind(), expire_on_commit=False) as stale:
        old_pipeline = stale.get(ScPipeline, pipeline.id)
        old_step = stale.get(ScPipelineStep, step.id)
        stale.commit()
        state.finish_step(db, pipeline, step, 'current', result(), result_version='new')
        response = state.fail_step(stale, old_pipeline, old_step, 'current', 'lost')
        assert response['status'] == 'skipped'
    db.refresh(step)
    db.refresh(pipeline)
    assert step.status == 'completed'
    assert step.result_data == result().result_data
    assert pipeline.metadata_json['output_version'] == 'new'


def test_obsolete_success_cannot_publish_version(database):
    db, pipeline, step = database
    state.claim_step(db, step, 'current', 'worker')
    response = state.finish_step(db, pipeline, step, 'obsolete', result(), result_version='wrong')
    assert response['status'] == 'skipped'
    assert pipeline.metadata_json['output_version'] == 'old'


def test_auxiliary_failure_restores_main_annotation_and_report(database):
    db, pipeline, step = database
    completed_at = datetime(2026, 1, 1)
    step.execution_context = {
        'auxiliary': True, 'previous_status': 'completed', 'previous_params': {'database': 'CellTypist'},
        'previous_completed_at': completed_at.isoformat(),
    }
    step.step_type = 'cell_annotation'
    report = ScPipelineStep(pipeline_id=pipeline.id, pipeline=pipeline, step_index=1, step_type='report', status='completed')
    report.id = 3
    db.add(report)
    db.commit()
    state.claim_step(db, step, 'current', 'worker')
    state.fail_step(db, pipeline, step, 'current', 'plot failed')
    assert step.status == 'completed'
    assert step.completed_at == completed_at
    assert step.params == {'database': 'CellTypist'}
    assert step.result_data['files'] == [{'name': 'old.csv'}]
    assert step.result_version == 'old'
    assert pipeline.metadata_json['output_version'] == 'old'
    assert pipeline.status == report.status == 'completed'
    assert step.error_message == 'plot failed'


def test_auxiliary_plot_without_annotation_does_not_advance_pipeline(database):
    db, pipeline, step = database
    step.step_type = 'cell_annotation'
    db.commit()
    state.claim_step(db, step, 'current', 'worker')
    state.finish_step(db, pipeline, step, 'current', result({'annotation_completed': False}), result_version='plot')
    assert step.status == 'pending'
    assert step.completed_at is None
    assert pipeline.status == 'in_progress'
    assert pipeline.current_step == 0


def test_unpublished_step_is_retried_with_its_original_task_id(database, monkeypatch):
    db, pipeline, step = database
    publish = Mock()
    monkeypatch.setattr(recovery.run_sc_pipeline_step, 'apply_async', publish)
    assert recovery.recover_step(db, pipeline, step) == 'published'
    publish.assert_called_once_with(args=(1, 7, 0, step.params), task_id='current')
    assert step.published_at is not None
    assert recovery.recover_step(db, pipeline, step) == 'unchanged'
    assert publish.call_count == 1
    assert recovery.recover_step(db, pipeline, step, now=step.published_at + timedelta(minutes=11)) == 'published'
    assert publish.call_count == 2


def test_publication_failure_keeps_the_submission_recoverable(database, monkeypatch):
    db, pipeline, step = database
    monkeypatch.setattr(recovery.run_sc_pipeline_step, 'apply_async', Mock(side_effect=RuntimeError('broker down')))
    with pytest.raises(RuntimeError, match='broker down'):
        recovery.recover_step(db, pipeline, step)
    assert step.status == 'queued'
    assert step.task_id == 'current'
    assert step.published_at is None


def test_unreachable_worker_is_not_declared_lost(database, monkeypatch):
    db, pipeline, step = database
    state.claim_step(db, step, 'current', 'worker')
    monkeypatch.setattr(recovery, 'task_is_lost', lambda *_: False)
    assert recovery.recover_step(db, pipeline, step) == 'unchanged'
    assert step.status == 'running'


def test_recovery_does_not_touch_a_live_scientific_subprocess(database, tmp_path, monkeypatch):
    from backend.app.scPipeline.service.output_manifest import execution_lock
    db, pipeline, step = database
    state.claim_step(db, step, 'current', 'worker')
    monkeypatch.setattr(recovery, 'task_is_lost', lambda *_: True)
    monkeypatch.setattr(recovery, 'pipeline_output_root', lambda *_: tmp_path)
    with execution_lock(tmp_path):
        assert recovery.recover_step(db, pipeline, step) == 'unchanged'
    assert step.status == 'running'
    assert recovery.recover_step(db, pipeline, step) == 'failed'
    assert step.status == 'error'


def test_unknown_task_can_be_recovered_after_timeout_and_lock_release(database, tmp_path, monkeypatch):
    db, pipeline, step = database
    state.claim_step(db, step, 'current', 'worker')
    monkeypatch.setattr(recovery, 'task_is_lost', lambda *_: False)
    monkeypatch.setattr(recovery, 'pipeline_output_root', lambda *_: tmp_path)
    now = step.started_at + timedelta(seconds=recovery.settings.SC_PIPELINE_STEP_TIMEOUT_SECONDS, minutes=6)
    assert recovery.recover_step(db, pipeline, step, now=now) == 'failed'


def test_worker_uses_saved_parameters_and_commits_only_finalized_outputs(database, tmp_path, monkeypatch):
    db, pipeline, step = database
    monkeypatch.setattr(worker, 'sync_db_session', lambda: nullcontext(db))
    monkeypatch.setattr(worker, 'pipeline_output_root', lambda *_: tmp_path)
    prepare = Mock(return_value=tmp_path / 'run')
    finalize = Mock()
    run = Mock(return_value=result())
    monkeypatch.setattr(worker, 'prepare_output_run', prepare)
    monkeypatch.setattr(worker, 'finalize_output_run', finalize)
    monkeypatch.setattr(worker, 'ScanpyPipelineRunner', lambda *_, **__: SimpleNamespace(run_step=run))
    task = worker.run_sc_pipeline_step
    task.push_request(id='current', hostname='worker')
    try:
        assert task.run(1, 7, 0, {'obsolete': True})['status'] == 'completed'
        assert task.run(1, 7, 0, {})['status'] == 'skipped'
    finally:
        task.pop_request()
    run.assert_called_once_with('data_load', {'sample_names': ['sample']})
    finalize.assert_called_once()
    assert pipeline.metadata_json['output_version'] == 'current'


def test_task_lost_requires_proof_from_celery():
    app = Mock()
    app.AsyncResult.return_value = SimpleNamespace(state='PENDING', info={})
    assert not state.task_is_lost(app, 'job')
    app.AsyncResult.return_value = SimpleNamespace(state='STARTED', info={'hostname': 'worker'})
    app.control.inspect.return_value.active.return_value = None
    assert not state.task_is_lost(app, 'job')
    app.control.inspect.return_value.active.return_value = {'worker': [{'id': 'job'}]}
    assert not state.task_is_lost(app, 'job')
    app.control.inspect.return_value.active.return_value = {'worker': []}
    assert state.task_is_lost(app, 'job')


def test_execution_state_migration_round_trip():
    path = Path(__file__).parents[2] / 'alembic/versions/2026-11-02-00_00_00-f0a1b2c3d4e5_sc_pipeline_execution_state.py'
    spec = spec_from_file_location('execution_migration', path)
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine('sqlite:///:memory:')
    metadata = MetaData()
    table = Table('sc_pipeline_step', metadata, Column('id', Integer, primary_key=True),
                  Column('status', String), Column('started_at', DateTime))
    metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(table.insert().values(id=1, status='running'))
        migration.op = Operations(MigrationContext.configure(connection))
        migration.upgrade()
        assert {'queued_at', 'published_at', 'result_version', 'execution_context', 'worker_hostname'} <= {
            column['name'] for column in inspect(connection).get_columns('sc_pipeline_step')
        }
        assert connection.scalar(text('SELECT status FROM sc_pipeline_step WHERE id=1')) == 'queued'
        migration.downgrade()
        assert connection.scalar(text('SELECT status FROM sc_pipeline_step WHERE id=1')) == 'running'
        assert {column['name'] for column in inspect(connection).get_columns('sc_pipeline_step')} == {'id', 'status', 'started_at'}
    engine.dispose()


class AsyncAdapter:
    def __init__(self, session):
        self.session = session

    async def execute(self, statement):
        return self.session.execute(statement)


@pytest.mark.anyio
async def test_pipeline_pagination_and_count_share_filters(database):
    from backend.app.scPipeline.crud.sc_pipeline import sc_pipeline_crud
    db, pipeline, step = database
    for index in range(2, 6):
        row = ScPipeline(user_id=7 if index < 5 else 8, name=f'project {index}', status='completed', current_step=6)
        row.id = index
        db.add(row)
    db.commit()
    adapter = AsyncAdapter(db)
    filters = {'keyword': 'project', 'status': 'completed', 'species': 'human', 'step_type': 'report'}
    first_page = await sc_pipeline_crud.list_by_user(adapter, 7, offset=0, limit=2, **filters)
    next_page = await sc_pipeline_crud.list_by_user(adapter, 7, offset=2, limit=2, **filters)
    assert len(first_page) == 2
    assert len(next_page) == 1
    assert {row.id for row in first_page}.isdisjoint(row.id for row in next_page)
    assert await sc_pipeline_crud.count_by_user(adapter, 7, **filters) == 3
    assert await sc_pipeline_crud.count_by_user(adapter, 7, keyword='%', status='completed') == 0


@pytest.mark.anyio
async def test_status_snapshot_defers_result_tables(database):
    from backend.app.scPipeline.crud.sc_pipeline import sc_pipeline_crud
    db, pipeline, step = database
    db.expunge_all()
    loaded = await sc_pipeline_crud.get_by_id(AsyncAdapter(db), 1, summary=True)
    assert loaded.steps[0].status == 'queued'
    assert 'result_data' in inspect(loaded.steps[0]).unloaded
    assert 'execution_context' in inspect(loaded.steps[0]).unloaded


@pytest.mark.anyio
async def test_list_projects_reads_summary_keys_without_overwriting_full_result(database):
    from backend.app.scPipeline.crud.sc_pipeline import sc_pipeline_crud
    db, pipeline, step = database
    full_result = {'stats': {'cells': 240}, 'files': [], 'message': 'done',
                   'tables': {'huge': ['long result']}, 'logs': ['large log']}
    step.result_data = full_result
    db.commit()
    db.expunge_all()
    listed = await sc_pipeline_crud.list_by_user(AsyncAdapter(db), 7)
    assert listed[0].steps[0].result_data == {'stats': {'cells': 240}, 'files': [], 'message': 'done'}
    assert not db.dirty
    db.commit()
    db.expire_all()
    assert db.get(ScPipelineStep, 2).result_data == full_result


def test_successful_auxiliary_plot_cannot_complete_a_failed_primary_annotation(database):
    db, pipeline, step = database
    step.step_type = 'cell_annotation'
    failed_at = datetime(2026, 1, 1)
    step.execution_context = {
        'auxiliary': True, 'previous_status': 'error',
        'previous_params': {'annotation_action': 'auto_annotation'},
        'previous_completed_at': failed_at.isoformat(), 'previous_error_message': 'primary annotation failed',
    }
    db.commit()
    state.claim_step(db, step, 'current', 'worker')
    state.finish_step(db, pipeline, step, 'current', result({'annotation_completed': True}), result_version='plot')
    assert step.status == pipeline.status == 'error'
    assert step.error_message == 'primary annotation failed'
    assert step.params == {'annotation_action': 'auto_annotation'}
    assert step.completed_at == failed_at
    assert step.result_data['annotation_completed'] is False
