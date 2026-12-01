"""Database transitions shared by the pipeline worker and its recovery task."""

from datetime import datetime

from sqlalchemy import select, update

from backend.app.scPipeline.model import ScPipeline, ScPipelineStep


ACTIVE_STATUSES = {'queued', 'running'}
LOST_STEP_MESSAGE = '任务执行进程已中断，请重新运行该步骤'
MAX_ERROR_MESSAGE_BYTES = 16_000


def truncate_error_message(message: str, max_bytes: int = MAX_ERROR_MESSAGE_BYTES) -> str:
    """Keep error messages safely within MySQL TEXT (64 KiB) limits."""
    text = str(message or '')
    raw = text.encode('utf-8', errors='replace')
    if len(raw) <= max_bytes:
        return text
    notice = f'\n... [错误信息过长，已截断，原始长度 {len(raw)} 字节] ...\n'
    notice_bytes = len(notice.encode('utf-8'))
    budget = max(256, max_bytes - notice_bytes)
    head_bytes = budget // 2
    tail_bytes = budget - head_bytes
    head = raw[:head_bytes].decode('utf-8', errors='ignore')
    tail = raw[-tail_bytes:].decode('utf-8', errors='ignore')
    return f'{head}{notice}{tail}'


def published_statement(step_id: int, task_id: str, now: datetime | None = None):
    return (
        update(ScPipelineStep)
        .where(ScPipelineStep.id == step_id, ScPipelineStep.task_id == task_id, ScPipelineStep.status == 'queued')
        .values(published_at=now or datetime.now())
    )


def claim_step(db, step: ScPipelineStep, task_id: str, hostname: str | None) -> bool:
    """A repeated delivery of the same task may only claim the queued row once."""
    now = datetime.now()
    db.execute(select(ScPipeline.id).where(ScPipeline.id == step.pipeline_id).with_for_update()).scalar_one()
    claimed = db.execute(
        update(ScPipelineStep)
        .where(
            ScPipelineStep.id == step.id,
            ScPipelineStep.task_id == task_id,
            ScPipelineStep.status == 'queued',
        )
        .values(status='running', started_at=now, worker_hostname=hostname, error_message=None)
    )
    if claimed.rowcount != 1:
        db.rollback()
        return False
    db.execute(update(ScPipeline).where(ScPipeline.id == step.pipeline_id).values(status='running', updated_at=now))
    db.commit()
    db.refresh(step)
    return True


def _lock_pipeline(db, pipeline: ScPipeline) -> None:
    # Submissions lock the same row, so they cannot interleave with a final transition.
    db.execute(select(ScPipeline.id).where(ScPipeline.id == pipeline.id).with_for_update()).scalar_one()


def _update_pipeline_state(db, pipeline: ScPipeline, *, completed_index: int | None = None) -> None:
    rows = db.execute(
        select(ScPipelineStep.status).where(ScPipelineStep.pipeline_id == pipeline.id)
    ).scalars().all()
    status = (
        'running' if any(value in ACTIVE_STATUSES for value in rows)
        else 'error' if 'error' in rows
        else 'completed' if rows and all(value in {'completed', 'skipped'} for value in rows)
        else 'in_progress'
    )
    values = {'status': status, 'updated_at': datetime.now()}
    if completed_index is not None:
        current_step = db.scalar(select(ScPipeline.current_step).where(ScPipeline.id == pipeline.id))
        values['current_step'] = max(current_step, completed_index + 1)
    db.execute(update(ScPipeline).where(ScPipeline.id == pipeline.id).values(**values))


def _auxiliary_snapshot(step: ScPipelineStep) -> dict:
    context = step.execution_context or {}
    return context if context.get('auxiliary') else {}


def _previous_completed_at(context: dict):
    value = context.get('previous_completed_at')
    return datetime.fromisoformat(value) if value else None


def finish_step(db, pipeline, step, task_id, run_result, *, result_version: str | None = None) -> dict:
    _lock_pipeline(db, pipeline)
    context = _auxiliary_snapshot(step)
    incomplete_aux = run_result.result_data.get('annotation_completed') is False
    status = 'pending' if incomplete_aux else 'completed'
    values = {
        'status': status,
        'result_path': run_result.result_path,
        'result_data': run_result.result_data,
        'result_version': result_version,
        'error_message': None,
        'completed_at': None if incomplete_aux else datetime.now(),
        'execution_context': None,
    }
    if context:
        status = context['previous_status']
        values.update(status=status, params=context.get('previous_params'),
                      completed_at=_previous_completed_at(context), error_message=context.get('previous_error_message'))
        values['result_data'] = {**run_result.result_data, 'annotation_completed': status == 'completed'}
    changed = db.execute(
        update(ScPipelineStep)
        .where(ScPipelineStep.id == step.id, ScPipelineStep.task_id == task_id, ScPipelineStep.status == 'running')
        .values(**values)
    )
    if changed.rowcount != 1:
        db.rollback()
        return {'status': 'skipped', 'message': 'Task state changed during execution'}
    if result_version:
        metadata = db.scalar(select(ScPipeline.metadata_json).where(ScPipeline.id == pipeline.id)) or {}
        db.execute(
            update(ScPipeline).where(ScPipeline.id == pipeline.id)
            .values(metadata_json={**metadata, 'output_version': result_version})
        )
    _update_pipeline_state(db, pipeline, completed_index=None if context or incomplete_aux else step.step_index)
    db.commit()
    return {'status': status, 'step_id': step.id}


def fail_step(db, pipeline, step, task_id, message: str, logs: list[str] | None = None) -> dict:
    """Failure of an auxiliary plot leaves the successful annotation intact."""
    _lock_pipeline(db, pipeline)
    now = datetime.now()
    safe_message = truncate_error_message(message)
    context = _auxiliary_snapshot(step)
    previous_data = step.result_data or {}
    error_logs = list(logs or [])
    error_logs.append(f'[{now:%Y-%m-%d %H:%M:%S}] {safe_message}')
    status = context.get('previous_status', 'pending') if context else 'error'
    values = {
        'status': status,
        'result_data': {**previous_data, 'logs': error_logs},
        'error_message': safe_message,
        'completed_at': _previous_completed_at(context) if context else now,
        'execution_context': None,
    }
    if context:
        values['params'] = context.get('previous_params')
    changed = db.execute(
        update(ScPipelineStep)
        .where(ScPipelineStep.id == step.id, ScPipelineStep.task_id == task_id, ScPipelineStep.status == 'running')
        .values(**values)
    )
    if changed.rowcount != 1:
        db.rollback()
        return {'status': 'skipped', 'message': 'Task state changed during execution'}
    _update_pipeline_state(db, pipeline)
    db.commit()
    return {'status': 'error', 'message': safe_message, 'step_id': step.id}


def task_is_lost(app, task_id: str, hostname: str | None = None) -> bool:
    """Unknown Celery state or an unreachable worker is not proof of failure."""
    result = app.AsyncResult(task_id)
    state = result.state
    if state in {'SUCCESS', 'FAILURE', 'REVOKED'}:
        return True
    if state != 'STARTED':
        return False
    info = result.info if isinstance(result.info, dict) else {}
    hostname = hostname or info.get('hostname')
    if not hostname:
        return False
    active = app.control.inspect(destination=[hostname], timeout=2).active()
    return bool(active and hostname in active) and all(
        item.get('id') != task_id for item in active[hostname] or []
    )
