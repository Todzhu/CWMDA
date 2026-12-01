from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.app.reporting.model import ReportJob
from backend.common.execution.process_control import ProcessCancelledError
from backend.database.sync_db import sync_db_session


CANCEL_REQUESTED_STATUSES = frozenset({'cancelling', 'cancelled'})
ACTIVE_REPORT_STATUSES = frozenset({'pending', 'running', 'cancelling'})


def claim_pending_report_job(db: Session, job_id: int, task_id: str | None) -> bool:
    result = db.execute(
        update(ReportJob)
        .where(ReportJob.id == job_id, ReportJob.status == 'pending')
        .values(status='running', error_message=None, task_id=task_id)
    )
    db.commit()
    return result.rowcount == 1


def report_cancel_requested(job_id: int) -> bool:
    with sync_db_session() as db:
        status = db.execute(select(ReportJob.status).where(ReportJob.id == job_id)).scalar_one_or_none()
    return status in CANCEL_REQUESTED_STATUSES


def raise_if_report_cancel_requested(job_id: int) -> None:
    if report_cancel_requested(job_id):
        raise ProcessCancelledError('任务已取消')
