import json
import re
import subprocess
import sys
from pathlib import Path
from shutil import rmtree

from celery import shared_task
from sqlalchemy import select, update

from backend.app.reporting.service.job_control import (
    claim_pending_report_job,
    raise_if_report_cancel_requested,
    report_cancel_requested,
)
from backend.app.reporting.service import reporting_service
from backend.common.execution.process_control import ProcessCancelledError, run_cancellable_process
from backend.common.socketio.actions import notify_user_task_sync
from backend.database.sync_db import sync_db_session
from backend.utils.timezone import timezone


def _notify_report_job(db, job, status: str) -> None:
    is_ok = status == 'completed'
    label = job.project_name or job.project_id or f'报告任务#{job.id}'
    title = f'结题报告完成: {label}' if is_ok else f'结题报告失败: {label}'
    content = (
        f'结题报告任务「{label}」已生成完成，请查看详情。'
        if is_ok
        else f'结题报告任务「{label}」生成失败，请查看运行日志。'
    )
    notify_user_task_sync(
        db,
        user_id=job.user_id,
        title=title,
        content=content,
        msg_type='task_completed' if is_ok else 'task_failed',
        related_type='report',
        related_id=job.id,
        payload={'type': 'reporting', 'job_id': job.id, 'project_type': job.project_type, 'status': status},
    )


def get_report_configs() -> dict[str, dict[str, Path]]:
    mock_report_root = reporting_service.build_mock_report_root()
    return {
        'proteomics': {
            'work_dir': mock_report_root / 'proteomics',
            'script': mock_report_root / 'proteomics' / 'mock_report_generator.py',
            'source_report': mock_report_root / 'proteomics' / 'snakemake_pipeline' / 'report_template',
        },
        'ptm': {
            'work_dir': mock_report_root / 'PTM',
            'script': mock_report_root / 'PTM' / 'mock_report_generator.py',
            'source_report': mock_report_root / 'PTM' / 'report',
        },
        'metabolism': {
            'work_dir': mock_report_root / 'Metabolism',
            'script': mock_report_root / 'Metabolism' / 'mock_report_generator.py',
            'source_report': mock_report_root / 'Metabolism' / 'report',
        },
        'rnaseq': {
            'work_dir': mock_report_root / 'RNAseq',
            'script': mock_report_root / 'RNAseq' / 'mock_report_generator.py',
            'source_report': mock_report_root / 'RNAseq' / 'report',
        },
    }


def get_report_config(project_type: str) -> dict[str, Path] | None:
    return get_report_configs().get(project_type)


def cleanup_report_output_dir(
    output_dir: Path,
    keep_filename: str = 'report.html',
    keep_filenames: set[str] | None = None,
) -> None:
    keep_names = {keep_filename, *(keep_filenames or set())}
    for item in output_dir.iterdir():
        if item.name in keep_names or (item.name.startswith('.report.pdf.') and item.name.endswith('.tmp')):
            continue
        if item.is_dir():
            rmtree(item, ignore_errors=True)
        else:
            item.unlink(missing_ok=True)


def ensure_report_date_in_html(report_html: Path, report_date: str) -> None:
    html = report_html.read_text(encoding='utf-8', errors='ignore')

    def replace_metadata_date(match: re.Match[str]) -> str:
        try:
            values = json.loads(match.group(2))
        except json.JSONDecodeError:
            return match.group(0)
        if not isinstance(values, list) or not values:
            return match.group(0)
        values[-1] = report_date
        payload = json.dumps(values, ensure_ascii=False).replace('</', '<\\/')
        return f'{match.group(1)}{payload}'

    updated = re.sub(
        r'(报告创建日期：)\s*(?:\d{4}-\d{2}-\d{2})?',
        lambda match: f'{match.group(1)}{report_date}',
        html,
    )
    updated = re.sub(
        r'(\["项目名称: ","项目编号: ","客户单位: ","客户姓名: ","报告日期: "\],)(\[[^\]]*\])',
        replace_metadata_date,
        updated,
        count=1,
    )
    updated = re.sub(
        r'(\["Project ID: ","Study name: ","Institute: ","Report date: "\],)(\[[^\]]*\])',
        replace_metadata_date,
        updated,
        count=1,
    )
    if updated != html:
        report_html.write_text(updated, encoding='utf-8')


@shared_task(name='run_mock_report', bind=True, max_retries=0)
def run_mock_report(self, job_id: int) -> dict:
    from backend.app.reporting.model import ReportJob

    with sync_db_session() as db:
        if not claim_pending_report_job(db, job_id, self.request.id):
            status = db.execute(select(ReportJob.status).where(ReportJob.id == job_id)).scalar_one_or_none()
            if status is None:
                return {'status': 'error', 'message': f'Report job {job_id} not found'}
            return {'status': status, 'message': '任务未处于等待执行状态'}
        stmt = select(ReportJob).where(ReportJob.id == job_id)
        job = db.execute(stmt).scalar_one_or_none()
        if not job:
            return {'status': 'error', 'message': f'Report job {job_id} not found'}

        report_config = get_report_config(job.project_type)
        if not report_config:
            error_message = f'Unsupported report project type: {job.project_type}'
            db.execute(
                update(ReportJob)
                .where(ReportJob.id == job_id)
                .values(status='failed', error_message=error_message, completed_at=timezone.now())
            )
            db.commit()
            _notify_report_job(db, job, 'failed')
            return {'status': 'error', 'message': error_message}

        script_path = report_config['script']
        source_report = report_config['source_report']
        output_dir = Path(job.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        log_path = output_dir / 'run.log'
        report_date = job.report_date.isoformat() if job.report_date else timezone.now().date().isoformat()

        def finish_cancelled() -> dict:
            log_path.write_text('任务已由用户取消', encoding='utf-8')
            cleanup_report_output_dir(output_dir, keep_filename='run.log')
            job.status = 'cancelled'
            job.report_html_path = None
            job.report_pdf_path = None
            job.error_message = None
            job.completed_at = timezone.now()
            db.commit()
            return {'status': 'cancelled', 'message': '任务已取消'}

        command = [
            sys.executable,
            str(script_path),
            '--project_name', job.project_name,
            '--project_id', job.project_id,
            '--report_date', report_date,
            '--client_org', job.client_org,
            '--client_name', job.client_name,
            '--n_case', str(job.n_case),
            '--n_control', str(job.n_control),
            '--case_name', job.case_name,
            '--control_name', job.control_name,
            '--output_dir', str(output_dir),
            '--source_report', str(source_report),
        ]

        try:
            raise_if_report_cancel_requested(job_id)
            result = run_cancellable_process(
                command,
                cwd=str(report_config['work_dir']),
                timeout=3600,
                should_cancel=lambda: report_cancel_requested(job_id),
            )
            command_text = ' '.join(command)
            log_parts = [
                f'COMMAND: {command_text}',
                '',
                'STDOUT:',
                result.stdout or '',
                '',
                'STDERR:',
                result.stderr or '',
            ]
            log_text = "\n".join(log_parts)
            log_path.write_text(log_text, encoding='utf-8')
            raise_if_report_cancel_requested(job_id)

            report_html = output_dir / 'report.html'
            if result.returncode != 0:
                error_message = result.stderr[-4000:] if result.stderr else '报表生成脚本执行失败'
                db.execute(
                    update(ReportJob)
                    .where(ReportJob.id == job_id)
                    .values(status='failed', error_message=error_message, completed_at=timezone.now())
                )
                db.commit()
                _notify_report_job(db, job, 'failed')
                return {'status': 'error', 'message': error_message}

            if not report_html.exists():
                error_message = '报表生成完成后未找到 report.html'
                db.execute(
                    update(ReportJob)
                    .where(ReportJob.id == job_id)
                    .values(status='failed', error_message=error_message, completed_at=timezone.now())
                )
                db.commit()
                _notify_report_job(db, job, 'failed')
                return {'status': 'error', 'message': error_message}

            ensure_report_date_in_html(report_html, report_date)
            cleanup_report_output_dir(output_dir)

            db.execute(
                update(ReportJob)
                .where(ReportJob.id == job_id)
                .values(
                    status='completed',
                    report_html_path=str(report_html),
                    error_message=None,
                    completed_at=timezone.now(),
                )
            )
            db.commit()
            _notify_report_job(db, job, 'completed')
            return {'status': 'completed', 'report_html_path': str(report_html)}
        except ProcessCancelledError:
            return finish_cancelled()
        except subprocess.TimeoutExpired:
            if report_cancel_requested(job_id):
                return finish_cancelled()
            error_message = '报表生成超时'
            log_path.write_text(error_message, encoding='utf-8')
            db.execute(
                update(ReportJob)
                .where(ReportJob.id == job_id)
                .values(status='failed', error_message=error_message, completed_at=timezone.now())
            )
            db.commit()
            _notify_report_job(db, job, 'failed')
            return {'status': 'error', 'message': error_message}
        except Exception as exc:
            if report_cancel_requested(job_id):
                return finish_cancelled()
            error_message = str(exc)
            log_path.write_text(error_message, encoding='utf-8')
            db.execute(
                update(ReportJob)
                .where(ReportJob.id == job_id)
                .values(status='failed', error_message=error_message, completed_at=timezone.now())
            )
            db.commit()
            _notify_report_job(db, job, 'failed')
            return {'status': 'error', 'message': error_message}
