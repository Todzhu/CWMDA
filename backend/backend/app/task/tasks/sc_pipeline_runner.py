from copy import deepcopy
import logging
from types import SimpleNamespace

from celery import shared_task
from sqlalchemy import select

from backend.app.scPipeline.model import ScPipeline, ScPipelineStep
from backend.app.scPipeline.service import ScanpyPipelineRunner, ScPipelineRunnerError
from backend.app.scPipeline.service.execution_state import claim_step, fail_step, finish_step
from backend.app.scPipeline.service.output_manifest import (
    finalize_output_run,
    pipeline_output_root,
    prepare_output_run,
)
from backend.common.execution.locks import execution_lock
from backend.common.socketio.actions import notify_user_task_sync
from backend.core.conf import settings
from backend.database.sync_db import sync_db_session

logger = logging.getLogger(__name__)


def _notify_pipeline_step(
    db,
    *,
    user_id: int,
    pipeline_id: int,
    pipeline_name: str,
    step_index: int,
    step_type: str,
    status: str,
) -> None:
    is_ok = status == 'completed'
    title = f'单细胞步骤完成: {pipeline_name}' if is_ok else f'单细胞步骤失败: {pipeline_name}'
    content = (
        f'单细胞流程「{pipeline_name}」步骤 {step_type} 已完成。'
        if is_ok
        else f'单细胞流程「{pipeline_name}」步骤 {step_type} 执行失败，请查看日志。'
    )
    notify_user_task_sync(
        db,
        user_id=user_id,
        title=title,
        content=content,
        msg_type='task_completed' if is_ok else 'task_failed',
        related_type='sc_pipeline',
        related_id=pipeline_id,
        payload={
            'type': 'sc_pipeline',
            'pipeline_id': pipeline_id,
            'step_index': step_index,
            'step_type': step_type,
            'status': status,
        },
    )


def _load_pipeline_and_step(db, pipeline_id: int, user_id: int, step_index: int):
    pipeline = db.execute(
        select(ScPipeline).where(ScPipeline.id == pipeline_id)
    ).scalar_one_or_none()
    if not pipeline or pipeline.user_id != user_id:
        return None, None
    step = db.execute(
        select(ScPipelineStep)
        .where(ScPipelineStep.pipeline_id == pipeline_id, ScPipelineStep.step_index == step_index)
    ).scalar_one_or_none()
    return pipeline, step


def _persist_failure(
    *,
    pipeline_id: int,
    user_id: int,
    step_index: int,
    task_id: str,
    message: str,
    logs: list[str],
) -> dict:
    with sync_db_session() as db:
        pipeline, step = _load_pipeline_and_step(db, pipeline_id, user_id, step_index)
        if not pipeline or not step:
            return {'status': 'error', 'message': message}
        outcome = fail_step(db, pipeline, step, task_id, message, logs)
        if outcome.get('status') != 'skipped':
            try:
                _notify_pipeline_step(
                    db,
                    user_id=user_id,
                    pipeline_id=pipeline_id,
                    pipeline_name=pipeline.name,
                    step_index=step_index,
                    step_type=step.step_type,
                    status='failed',
                )
            except Exception:
                logger.warning(
                    'Failed to notify user for failed scPipeline step pipeline_id=%s step_index=%s',
                    pipeline_id,
                    step_index,
                    exc_info=True,
                )
        return outcome


@shared_task(name='run_sc_pipeline_step', bind=True, max_retries=0)
def run_sc_pipeline_step(self, pipeline_id: int, user_id: int, step_index: int, params: dict) -> dict:
    """Claim a durable submission, compute privately with no DB session open, then publish."""
    with sync_db_session() as db:
        pipeline, step = _load_pipeline_and_step(db, pipeline_id, user_id, step_index)
        if not pipeline:
            return {'status': 'error', 'message': f'Pipeline {pipeline_id} not found'}
        if not step:
            return {'status': 'error', 'message': f'Pipeline step {step_index} not found'}
        root = pipeline_output_root(pipeline, user_id)

    try:
        with execution_lock(root) as lock_fd:
            # Phase 1: short-lived DB transaction to claim step & snapshot immutable parameters.
            with sync_db_session() as db:
                pipeline, step = _load_pipeline_and_step(db, pipeline_id, user_id, step_index)
                if not pipeline:
                    return {'status': 'error', 'message': f'Pipeline {pipeline_id} not found'}
                if not step:
                    return {'status': 'error', 'message': f'Pipeline step {step_index} not found'}
                if not claim_step(db, step, self.request.id, self.request.hostname):
                    return {'status': 'skipped', 'message': 'Task is obsolete or already claimed'}

                # The database remains authoritative if a delayed delivery carries old arguments.
                effective_params = deepcopy(step.params or {})
                step_type = step.step_type
                source_version = (pipeline.metadata_json or {}).get('output_version')
                pipeline_snapshot = SimpleNamespace(
                    id=pipeline.id,
                    name=pipeline.name,
                    species=pipeline.species,
                    metadata_json=deepcopy(pipeline.metadata_json or {}),
                )

            # Phase 2: long-running compute with NO database connection or transaction held open.
            runner = None
            try:
                run_root = prepare_output_run(
                    root,
                    self.request.id,
                    step_type,
                    effective_params,
                    source_version=source_version,
                )
                runner = ScanpyPipelineRunner(
                    pipeline_snapshot,
                    user_id,
                    output_root=run_root,
                    timeout_seconds=settings.SC_PIPELINE_STEP_TIMEOUT_SECONDS,
                    execution_lock_fd=lock_fd,
                )
                result = runner.run_step(step_type, effective_params)
                finalize_output_run(run_root, step_type, effective_params)
            except Exception as exc:
                message = str(exc) if isinstance(exc, ScPipelineRunnerError) else f'步骤执行失败: {exc}'
                logs = runner.read_step_logs(step_type) if runner is not None else []
                return _persist_failure(
                    pipeline_id=pipeline_id,
                    user_id=user_id,
                    step_index=step_index,
                    task_id=self.request.id,
                    message=message,
                    logs=logs,
                )

            # Phase 3: fresh DB session to publish results; catch persistence errors so step never hangs.
            try:
                with sync_db_session() as db:
                    pipeline, step = _load_pipeline_and_step(db, pipeline_id, user_id, step_index)
                    if not pipeline or not step:
                        return {'status': 'skipped', 'message': 'Pipeline or step removed during execution'}
                    outcome = finish_step(
                        db, pipeline, step, self.request.id, result, result_version=self.request.id,
                    )
                    if outcome.get('status') != 'skipped':
                        try:
                            _notify_pipeline_step(
                                db,
                                user_id=user_id,
                                pipeline_id=pipeline_id,
                                pipeline_name=pipeline.name,
                                step_index=step_index,
                                step_type=step.step_type,
                                status='completed',
                            )
                        except Exception:
                            logger.warning(
                                'Failed to notify user for completed scPipeline step pipeline_id=%s step_index=%s',
                                pipeline_id,
                                step_index,
                                exc_info=True,
                            )
                    return outcome
            except Exception as exc:
                logger.exception(
                    'Failed to persist completed scPipeline step pipeline_id=%s step_index=%s',
                    pipeline_id,
                    step_index,
                )
                logs = runner.read_step_logs(step_type) if runner is not None else []
                return _persist_failure(
                    pipeline_id=pipeline_id,
                    user_id=user_id,
                    step_index=step_index,
                    task_id=self.request.id,
                    message=f'步骤结果写入数据库失败: {exc}',
                    logs=logs,
                )
    except BlockingIOError:
        # The scientific subprocess may outlive Celery. Leave the queued row for recovery.
        return {'status': 'skipped', 'message': 'Pipeline execution lock is still held'}
