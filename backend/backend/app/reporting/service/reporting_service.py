from pathlib import Path

from backend.core.conf import settings
from backend.core.path_conf import BASE_PATH


class ReportingService:
    @staticmethod
    def build_mock_report_root() -> Path:
        configured = (settings.REPORT_TEMPLATES_ROOT or '').strip()
        return Path(configured) if configured else BASE_PATH / 'app' / 'reporting' / 'mock_report'

    @staticmethod
    def build_output_dir(user_id: int, job_id: int) -> Path:
        configured = (settings.MEDIAN_DIR or '').strip()
        median_dir = Path(configured) if configured else BASE_PATH / 'median'
        return median_dir / str(user_id) / 'reporting' / str(job_id)

    @staticmethod
    def build_legacy_output_dir(user_id: int, job_id: int) -> Path:
        return BASE_PATH.parent.parent.parent / 'report_outputs' / str(user_id) / 'reporting' / str(job_id)

    @staticmethod
    def build_report_url(job_id: int, file_path: str = 'report.html') -> str:
        safe_path = file_path.lstrip('/')
        return f'/api/v1/sys/reporting/jobs/{job_id}/report/{safe_path}'

    @staticmethod
    def resolve_report_file(output_dir: str | Path, file_path: str) -> Path:
        base_dir = Path(output_dir).resolve()
        target = (base_dir / file_path.lstrip('/')).resolve()
        if base_dir != target and base_dir not in target.parents:
            raise ValueError('Invalid report file path')
        return target


reporting_service = ReportingService()
