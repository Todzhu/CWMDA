from __future__ import annotations

import asyncio
import hashlib
import json

from contextlib import suppress
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select, update

from backend.app.cloudTools.model import AnalysisTask
from backend.app.cloudTools.model.analysis_task import AnalysisSubmissionGuard
from backend.common.execution.locks import execution_lock
from backend.common.exception import errors
from backend.common.log import log
from backend.core.conf import settings
from backend.database.db import async_db_session

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession
    from sqlalchemy.orm import Session

ACTIVE_STATUSES = ('pending', 'running', 'cancelling')


def _utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AnalysisTaskService:
    def __init__(self) -> None:
        self._reconcile_task: asyncio.Task | None = None

    @staticmethod
    def build_fingerprint(*, tool_id: int, request_data: Any) -> str:
        file_contents = {
            key: hashlib.sha256(value.encode()).hexdigest()
            for key, value in sorted(request_data.file_contents.items())
        }
        payload = {
            'tool_id': tool_id,
            'files': request_data.files,
            'file_contents': file_contents,
            'file_urls': request_data.file_urls,
            'params': request_data.params,
        }
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'), default=str)
        return hashlib.sha256(canonical.encode()).hexdigest()

    async def create_guarded(
        self,
        db: AsyncSession,
        task: AnalysisTask,
        *,
        fingerprint: str,
    ) -> AnalysisTask:
        # Preflight has only read inputs. End its MySQL snapshot before acquiring the guard.
        await db.commit()
        async with db.begin():
            guard = select(AnalysisSubmissionGuard.id).where(AnalysisSubmissionGuard.id == 1).with_for_update()
            (await db.execute(guard)).scalar_one()
            await self._validate_submission(db, user_id=task.user_id, fingerprint=fingerprint)
            task.submission_fingerprint = fingerprint
            db.add(task)
        return task

    @staticmethod
    async def _validate_submission(db: AsyncSession, *, user_id: int, fingerprint: str) -> None:
        global_count = (
            await db.execute(
                select(func.count()).select_from(AnalysisTask).where(AnalysisTask.status.in_(ACTIVE_STATUSES))
            )
        ).scalar_one()
        user_count = (
            await db.execute(
                select(func.count())
                .select_from(AnalysisTask)
                .where(AnalysisTask.user_id == user_id, AnalysisTask.status.in_(ACTIVE_STATUSES))
            )
        ).scalar_one()
        duplicate = (
            await db.execute(
                select(AnalysisTask.id)
                .where(
                    AnalysisTask.user_id == user_id,
                    AnalysisTask.status.in_(ACTIVE_STATUSES),
                    AnalysisTask.submission_fingerprint == fingerprint,
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        AnalysisTaskService._validate_limits(
            global_count=int(global_count),
            user_count=int(user_count),
            duplicate=duplicate is not None,
        )

    @staticmethod
    def _validate_limits(*, global_count: int, user_count: int, duplicate: bool) -> None:
        if duplicate:
            raise errors.ConflictError(msg='相同分析任务正在执行，请勿重复提交')
        if user_count >= settings.ANALYSIS_TASK_MAX_ACTIVE_PER_USER:
            raise errors.RequestError(code=429, msg='当前用户运行中的分析任务过多，请稍后再试')
        if global_count >= settings.ANALYSIS_TASK_MAX_ACTIVE_GLOBAL:
            raise errors.RequestError(code=429, msg='平台分析任务已达到并发上限，请稍后再试')

    @staticmethod
    def stale_reason(task: AnalysisTask, *, now: datetime) -> str | None:
        if task.status == 'pending' and task.created_at < now - timedelta(
            seconds=settings.ANALYSIS_TASK_PENDING_TIMEOUT_SECONDS
        ):
            return '任务排队超时，已自动终止'
        if (
            task.status == 'running'
            and task.started_at
            and task.started_at < now - timedelta(seconds=settings.ANALYSIS_TASK_RUNNING_TIMEOUT_SECONDS)
        ):
            return '任务运行超时，已自动终止'
        return None

    async def reconcile_stale_tasks(self) -> int:
        now = _utc_now_naive()
        async with async_db_session() as db:
            result = await db.execute(
                select(
                    AnalysisTask.id,
                    AnalysisTask.user_id,
                    AnalysisTask.status,
                    AnalysisTask.output_dir,
                    AnalysisTask.created_at,
                    AnalysisTask.started_at,
                ).where(AnalysisTask.status.in_(ACTIVE_STATUSES))
            )
            stale: list[tuple[Any, str]] = []
            recovered = 0
            for task in result.all():
                if task.status == 'cancelling' and task.output_dir:
                    # Both worker and supervisor hold this lock until cleanup finishes.
                    try:
                        with execution_lock(Path(task.output_dir)):
                            transition = await db.execute(cancelled_task_update(task.id))
                            recovered += transition.rowcount
                    except BlockingIOError:
                        pass
                    continue
                reason = self.stale_reason(task, now=now)
                if reason:
                    stale.append((task, reason))
            if stale:
                from backend.app.cloudTools.model import UserMessage
                from backend.common.socketio.actions import task_notification

                transitioned = []
                for task, reason in stale:
                    update_result = await db.execute(
                        update(AnalysisTask)
                        .where(AnalysisTask.id == task.id, AnalysisTask.status == task.status)
                        .values(status='failed', error_message=reason, completed_at=now)
                    )
                    if update_result.rowcount == 1:
                        transitioned.append((task, reason))
                        db.add(
                            UserMessage(
                                user_id=task.user_id,
                                title=f'任务超时: #{task.id}',
                                content=f'您的分析任务（ID: {task.id}）{reason}。',
                                msg_type='task_failed',
                                related_type='cloud_tool',
                                related_id=task.id,
                            )
                        )
                await db.commit()
                for task, reason in transitioned:
                    with suppress(Exception):
                        await task_notification(
                            task.user_id,
                            f'分析任务 #{task.id} {reason}',
                        )
                return len(transitioned) + recovered
            if recovered:
                await db.commit()
            return recovered

    def start_reconciler(self) -> None:
        if self._reconcile_task and not self._reconcile_task.done():
            return
        self._reconcile_task = asyncio.create_task(self._reconcile_loop())

    async def stop_reconciler(self) -> None:
        if not self._reconcile_task:
            return
        self._reconcile_task.cancel()
        with suppress(asyncio.CancelledError):
            await self._reconcile_task
        self._reconcile_task = None

    async def _reconcile_loop(self) -> None:
        while True:
            try:
                reconciled = await self.reconcile_stale_tasks()
                if reconciled:
                    log.info(f'已对账 {reconciled} 个分析任务的终态')
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.exception(f'分析任务状态对账失败：{exc!s}')
            await asyncio.sleep(settings.ANALYSIS_TASK_RECONCILE_INTERVAL_SECONDS)


def cancelled_task_update(task_id: int):
    return update(AnalysisTask).where(
        AnalysisTask.id == task_id, AnalysisTask.status == 'cancelling',
    ).values(status='cancelled', completed_at=_utc_now_naive(), error_message='任务已由用户取消')


def finish_cancelled_analysis_task(db: Session, task_id: int) -> bool:
    result = db.execute(cancelled_task_update(task_id))
    db.commit()
    return result.rowcount == 1


def claim_pending_analysis_task(db: Session, task_id: int) -> bool:
    result = db.execute(
        update(AnalysisTask)
        .where(AnalysisTask.id == task_id, AnalysisTask.status == 'pending')
        .values(status='running', started_at=_utc_now_naive(), error_message=None)
    )
    db.commit()
    return result.rowcount == 1


def finish_running_analysis_task(
    db: Session,
    task_id: int,
    *,
    status: str,
    error_message: str | None = None,
) -> bool:
    result = db.execute(
        update(AnalysisTask)
        .where(AnalysisTask.id == task_id, AnalysisTask.status == 'running')
        .values(status=status, error_message=error_message, completed_at=_utc_now_naive())
    )
    db.commit()
    return result.rowcount == 1


analysis_task_service = AnalysisTaskService()
