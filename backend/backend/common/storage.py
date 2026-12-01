"""Unified configurable storage roots and per-user workspace path builders."""

from __future__ import annotations

from pathlib import Path

from backend.core.conf import settings
from backend.core.path_conf import BASE_PATH, TOOLS_DIR


def get_median_dir() -> Path:
    configured = (settings.MEDIAN_DIR or '').strip()
    return Path(configured) if configured else BASE_PATH / 'median'


def get_tools_dir() -> Path:
    configured = (settings.TOOLS_DIR or '').strip()
    return Path(configured) if configured else TOOLS_DIR


def get_report_templates_root() -> Path:
    configured = (settings.REPORT_TEMPLATES_ROOT or '').strip()
    return Path(configured) if configured else BASE_PATH / 'app' / 'reporting' / 'mock_report'


def user_root_dir(user_id: int) -> Path:
    return get_median_dir() / str(user_id)


def user_tasks_dir(user_id: int) -> Path:
    return user_root_dir(user_id) / 'tasks'


def user_temp_dir(user_id: int) -> Path:
    return user_root_dir(user_id) / 'temp'


def user_reporting_dir(user_id: int, job_id: int) -> Path:
    return user_root_dir(user_id) / 'reporting' / str(job_id)


def user_sc_pipeline_dir(user_id: int, pipeline_id: int) -> Path:
    return user_root_dir(user_id) / 'sc-pipeline' / str(pipeline_id)
