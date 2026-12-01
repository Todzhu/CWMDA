from fastapi import FastAPI

from backend.alembic.filters import RETIRED_TABLES, include_object
from backend.app.router import router
from backend.app.task.celery import celery_app
from backend.app.task.tasks import tasks  # noqa: F401
from backend.common.model import MappedBase


def test_remaining_business_routes_and_tasks_are_registered() -> None:
    app = FastAPI()
    app.include_router(router)
    paths = app.openapi()['paths']
    for prefix in (
        '/api/v1/auth',
        '/api/v1/sc-pipeline',
        '/api/v1/sys/analysis-tools',
        '/api/v1/sys/my-data',
        '/api/v1/sys/reporting',
        '/api/v1/project-info',
    ):
        assert any(path.startswith(prefix) for path in paths)
    assert not any('/bio-agent' in path for path in paths)
    assert 'run_bio_agent' not in celery_app.tasks
    assert 'run_bio_agent' not in celery_app.conf.task_routes
    assert {
        'run_r_script',
        'run_sc_pipeline_step',
        'run_mock_report',
        'run_single_cell_qc_report',
    } <= set(celery_app.tasks)
    assert not RETIRED_TABLES.intersection(MappedBase.metadata.tables)


def test_retired_tables_are_preserved_by_autogenerate() -> None:
    for name in RETIRED_TABLES:
        assert not include_object(None, name, 'table', True, None)
        assert include_object(None, name, 'table', False, None)
    assert include_object(None, 'unrelated_obsolete_table', 'table', True, None)
    assert include_object(None, 'status', 'column', True, None)
