import time

from pathlib import Path

from celery import shared_task
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from backend.app.reporting.model import ReportJob, SingleCellQcReport
from backend.app.reporting.service.job_control import (
    claim_pending_report_job,
    raise_if_report_cancel_requested,
    report_cancel_requested,
)
from backend.app.reporting.service.pdf_renderer import render_html_pdf
from backend.app.reporting.single_cell_qc.discovery import FastqFileSnapshot, FastqPairSnapshot
from backend.app.reporting.single_cell_qc.fastp_result import load_fastp_result
from backend.app.reporting.single_cell_qc.fastp_runner import FastpRunner
from backend.app.reporting.single_cell_qc.report_generator import render_single_cell_qc_html
from backend.common.execution.process_control import ProcessCancelledError
from backend.common.socketio.actions import notify_user_task_sync
from backend.core.conf import settings
from backend.database.sync_db import sync_db_session
from backend.utils.timezone import timezone


def snapshot_pairs(snapshot: dict) -> tuple[FastqPairSnapshot, ...]:
    pairs: list[FastqPairSnapshot] = []
    for pair in snapshot.get('pairs', []):
        r1 = pair['r1']
        r2 = pair['r2']
        pairs.append(
            FastqPairSnapshot(
                pair_key=pair['pair_key'],
                lane=pair.get('lane'),
                r1=FastqFileSnapshot(
                    path=r1['path'],
                    size=int(r1['size']),
                    mtime_ns=int(r1['mtime_ns']),
                    read=1,
                    read_length=int(r1['read_length']),
                ),
                r2=FastqFileSnapshot(
                    path=r2['path'],
                    size=int(r2['size']),
                    mtime_ns=int(r2['mtime_ns']),
                    read=2,
                    read_length=int(r2['read_length']),
                ),
            )
        )
    return tuple(pairs)


def _safe_error(exc: Exception) -> str:
    message = str(exc).strip()
    if not message or '/' in message or '\\' in message:
        return '单细胞质控任务执行失败，请联系管理员'
    return message[:1000]


@shared_task(name='run_single_cell_qc_report', bind=True, max_retries=0)
def run_single_cell_qc_report(self, job_id: int) -> dict:
    report_html: Path | None = None
    report_pdf: Path | None = None
    with sync_db_session() as db:
        if not claim_pending_report_job(db, job_id, self.request.id):
            status = db.execute(select(ReportJob.status).where(ReportJob.id == job_id)).scalar_one_or_none()
            if status is None:
                return {'status': 'error', 'message': '单细胞质控任务不存在'}
            return {'status': status, 'message': '任务未处于等待执行状态'}
        result = db.execute(
            select(ReportJob)
            .options(joinedload(ReportJob.single_cell_qc).joinedload(SingleCellQcReport.samples))
            .where(ReportJob.id == job_id)
        ).unique()
        job = result.scalar_one_or_none()
        if job is None or job.single_cell_qc is None:
            return {'status': 'error', 'message': '单细胞质控任务不存在'}
        config = job.single_cell_qc
        output_dir = Path(job.output_dir)
        internal_dir = output_dir / 'internal' / 'fastp'
        work_dir = output_dir / 'internal' / 'work'
        output_dir.mkdir(parents=True, exist_ok=True)
        internal_dir.mkdir(parents=True, exist_ok=True)
        work_dir.mkdir(parents=True, exist_ok=True)
        report_html = output_dir / 'report.html'
        report_pdf = output_dir / 'report.pdf'

        def finish_cancelled() -> dict:
            report_html.unlink(missing_ok=True)
            report_pdf.unlink(missing_ok=True)
            for sample in config.samples:
                if sample.status == 'running':
                    sample.status = 'pending'
                    sample.error_message = None
                    sample.completed_at = None
            now = timezone.now()
            config.stage = 'cancelled'
            config.current_sample = None
            config.completed_at = now
            config.completed_samples = sum(sample.status == 'completed' for sample in config.samples)
            job.status = 'cancelled'
            job.report_html_path = None
            job.report_pdf_path = None
            job.error_message = None
            job.completed_at = now
            db.commit()
            return {'status': 'cancelled', 'message': '任务已取消'}

        task_deadline = time.monotonic() + max(1, int(settings.SC_QC_TASK_TIMEOUT_SECONDS))

        def check_task_timeout() -> None:
            if time.monotonic() > task_deadline:
                raise TimeoutError('单细胞质控报告任务总耗时超过平台上限')

        try:
            job.error_message = None
            job.task_id = self.request.id
            job.report_html_path = None
            job.report_pdf_path = None
            config.stage = 'validating'
            config.current_sample = None
            config.started_at = config.started_at or timezone.now()
            config.completed_at = None
            raise_if_report_cancel_requested(job_id)
            check_task_timeout()
            for sample in config.samples:
                if sample.status == 'running':
                    sample.status = 'pending'
                for pair in snapshot_pairs(sample.fastq_snapshot):
                    raise_if_report_cancel_requested(job_id)
                    pair.r1.validate_unchanged()
                    pair.r2.validate_unchanged()
            db.commit()

            runner = FastpRunner(
                executable=settings.SC_QC_FASTP_BIN,
                threads=settings.SC_QC_FASTP_THREADS,
                timeout_seconds=settings.SC_QC_SAMPLE_TIMEOUT_SECONDS,
            )
            should_cancel = lambda: report_cancel_requested(job_id)
            config.fastp_version = config.fastp_version or runner.version(should_cancel)
            config.stage = 'fastp'
            config.completed_samples = sum(sample.status == 'completed' for sample in config.samples)
            db.commit()

            sample_views: list[dict] = []
            for sample in config.samples:
                raise_if_report_cancel_requested(job_id)
                check_task_timeout()
                json_path = internal_dir / f'{sample.id}.json'
                can_reuse = sample.status == 'completed' and json_path.is_file()
                if can_reuse:
                    try:
                        stats = load_fastp_result(json_path)
                    except Exception:
                        can_reuse = False
                if not can_reuse:
                    config.current_sample = sample.sample_id
                    sample.status = 'running'
                    sample.error_message = None
                    sample.started_at = timezone.now()
                    sample.completed_at = None
                    db.commit()
                    try:
                        runner.run_sample(
                            snapshot_pairs(sample.fastq_snapshot),
                            json_path,
                            work_dir,
                            should_cancel=should_cancel,
                        )
                        stats = load_fastp_result(json_path)
                    except ProcessCancelledError:
                        raise
                    except Exception as exc:
                        sample.status = 'failed'
                        sample.error_message = _safe_error(exc)
                        db.commit()
                        raise
                    sample.fastp_json_path = str(json_path)
                    sample.normalized_stats = stats
                    sample.status = 'completed'
                    sample.completed_at = timezone.now()
                    config.completed_samples = sum(item.status == 'completed' for item in config.samples)
                    db.commit()
                else:
                    sample.normalized_stats = stats
                sample_views.append(
                    {
                        'sample_id': sample.sample_id,
                        'input_size': sample.input_size,
                        'pair_count': sample.pair_count,
                        'r1_read_lengths': sample.r1_read_lengths,
                        'r2_read_lengths': sample.r2_read_lengths,
                        'fastq_snapshot': sample.fastq_snapshot,
                        'stats': stats,
                    }
                )

            config.current_sample = None
            raise_if_report_cancel_requested(job_id)
            config.stage = 'aggregating'
            db.commit()
            report_context = {
                'report_no': config.report_no,
                'report_title': config.report_title,
                'report_date': job.report_date,
                'main_project_no': config.main_project_no,
                'project_name': config.project_name,
                'client_org': config.client_org,
                'client_name': config.client_name,
                'species': config.species,
                'platform': config.platform,
                'fastp_version': config.fastp_version,
                'template_version': config.template_version,
                'snapshot_at': config.snapshot_at,
            }
            config.stage = 'rendering_html'
            db.commit()
            render_single_cell_qc_html(
                report_context,
                sample_views,
                report_html,
                rscript_bin=settings.SC_QC_RSCRIPT_BIN,
                should_cancel=should_cancel,
            )
            raise_if_report_cancel_requested(job_id)
            config.stage = 'rendering_pdf'
            db.commit()
            render_html_pdf(report_html, report_pdf)
            raise_if_report_cancel_requested(job_id)

            now = timezone.now()
            config.stage = 'completed'
            config.completed_at = now
            config.current_sample = None
            config.completed_samples = config.total_samples
            job.status = 'completed'
            job.report_html_path = str(report_html)
            job.report_pdf_path = str(report_pdf)
            job.completed_at = now
            job.error_message = None
            db.commit()
            notify_user_task_sync(
                db,
                user_id=job.user_id,
                title=f'单细胞质控报告完成: {job.project_name or job.project_id}',
                content=f'单细胞质控报告「{job.project_name or job.project_id}」已生成完成。',
                msg_type='task_completed',
                related_type='report',
                related_id=job.id,
                payload={'type': 'single_cell_qc', 'job_id': job.id, 'status': 'completed'},
            )
            return {'status': 'completed', 'report_html_path': str(report_html)}
        except ProcessCancelledError:
            return finish_cancelled()
        except Exception as exc:
            if report_cancel_requested(job_id):
                return finish_cancelled()
            report_html.unlink(missing_ok=True)
            report_pdf.unlink(missing_ok=True)
            config.stage = 'failed'
            config.current_sample = None
            job.status = 'failed'
            job.report_html_path = None
            job.report_pdf_path = None
            job.error_message = _safe_error(exc)
            job.completed_at = timezone.now()
            db.commit()
            notify_user_task_sync(
                db,
                user_id=job.user_id,
                title=f'单细胞质控报告失败: {job.project_name or job.project_id}',
                content=f'单细胞质控报告「{job.project_name or job.project_id}」生成失败，请查看详情。',
                msg_type='task_failed',
                related_type='report',
                related_id=job.id,
                payload={'type': 'single_cell_qc', 'job_id': job.id, 'status': 'failed'},
            )
            return {'status': 'error', 'message': job.error_message}
