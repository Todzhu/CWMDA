"""Recover queued messages and interrupted steps independently of page visits."""

import logging
from datetime import datetime, timedelta

from celery import shared_task
from sqlalchemy import select

from backend.app.scPipeline.model import ScPipeline, ScPipelineStep
from backend.app.scPipeline.service.execution_state import LOST_STEP_MESSAGE, fail_step, published_statement, task_is_lost
from backend.app.scPipeline.service.output_manifest import pipeline_output_root
from backend.app.task.tasks.sc_pipeline_runner import _notify_pipeline_step, run_sc_pipeline_step
from backend.common.execution.locks import execution_lock
from backend.core.conf import settings
from backend.database.sync_db import sync_db_session


logger = logging.getLogger(__name__)
REPUBLISH_AFTER = timedelta(minutes=10)
INTERRUPTED_GRACE = timedelta(minutes=5)


def recover_step(db, pipeline, step, *, now: datetime | None = None) -> str:
    now = now or datetime.now()
    task_id = step.task_id
    if not task_id:
        return 'unchanged'
    if step.status == 'queued':
        if step.published_at and now - step.published_at < REPUBLISH_AFTER:
            return 'unchanged'
        # Duplicate broker deliveries lose the worker's claim CAS.
        run_sc_pipeline_step.apply_async(
            args=(pipeline.id, pipeline.user_id, step.step_index, step.params or {}), task_id=task_id,
        )
        db.execute(published_statement(step.id, task_id, now))
        db.commit()
        return 'published'
    if step.status != 'running':
        return 'unchanged'

    timed_out = step.started_at and now - step.started_at > (
        timedelta(seconds=settings.SC_PIPELINE_STEP_TIMEOUT_SECONDS) + INTERRUPTED_GRACE
    )
    try:
        lost = task_is_lost(run_sc_pipeline_step.app, task_id, step.worker_hostname)
    except Exception:
        lost = False
    if not lost and not timed_out:
        return 'unchanged'
    try:
        # The scientific process holds this same lock; keep it through the database transition.
        with execution_lock(pipeline_output_root(pipeline, pipeline.user_id)):
            response = fail_step(db, pipeline, step, task_id, LOST_STEP_MESSAGE)
    except BlockingIOError:
        return 'unchanged'
    if response['status'] == 'error':
        try:
            _notify_pipeline_step(
                db,
                user_id=pipeline.user_id,
                pipeline_id=pipeline.id,
                pipeline_name=pipeline.name,
                step_index=step.step_index,
                step_type=step.step_type,
                status='error',
            )
        except Exception:
            logger.warning('Failed to notify user for recovered scPipeline step %s', step.id, exc_info=True)
        return 'failed'
    return 'unchanged'


@shared_task(name='recover_sc_pipeline_steps', max_retries=0)
def recover_sc_pipeline_steps() -> dict:
    counts = {'published': 0, 'failed': 0, 'unchanged': 0, 'errors': 0}
    now = datetime.now()
    with sync_db_session() as db:
        candidates = db.execute(
            select(ScPipelineStep.id).where(ScPipelineStep.status.in_({'queued', 'running'}))
        ).scalars().all()
    for step_id in candidates:
        # Isolate transactions so one broker or backend failure cannot roll back another step.
        with sync_db_session() as db:
            step = db.get(ScPipelineStep, step_id)
            if step is None:
                continue
            pipeline = db.execute(
                select(ScPipeline).where(ScPipeline.id == step.pipeline_id)
            ).scalar_one_or_none()
            if pipeline is None:
                continue
            try:
                counts[recover_step(db, pipeline, step, now=now)] += 1
            except Exception:
                db.rollback()
                logger.exception('Failed to recover scPipeline step %s', step_id)
                counts['errors'] += 1
    return counts
