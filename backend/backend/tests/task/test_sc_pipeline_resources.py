import pytest

from pydantic import ValidationError

from backend.app.scPipeline.service import common
from backend.app.task.celery import celery_app
from backend.core.conf import Settings, settings


def test_pipeline_tasks_use_dedicated_queue_without_changing_other_routes():
    assert celery_app.conf.task_routes['run_sc_pipeline_step'] == {'queue': settings.SC_PIPELINE_QUEUE}
    assert celery_app.conf.task_routes['run_single_cell_qc_report'] == {'queue': settings.SC_QC_CELERY_QUEUE}
    assert celery_app.conf.task_default_queue == 'celery'
    assert settings.SC_PIPELINE_QUEUE == 'sc_pipeline'
    assert settings.SC_PIPELINE_THREADS == 8
    assert settings.SC_PIPELINE_CONCURRENCY == 1


def test_explicit_pipeline_thread_budget_overrides_inherited_library_limits():
    environment = {
        'OMP_NUM_THREADS': '64', 'OPENBLAS_NUM_THREADS': '32',
        'MKL_NUM_THREADS': '64', 'NUMBA_NUM_THREADS': '64', 'PATH': '/unchanged',
    }
    assert common.apply_thread_limits(environment, threads=3) is environment
    for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS',
                'NUMEXPR_NUM_THREADS', 'BLIS_NUM_THREADS', 'NUMBA_NUM_THREADS'):
        assert environment[key] == '3'
    assert environment['MALLOC_ARENA_MAX'] == '2'
    assert environment['PATH'] == '/unchanged'


def test_unspecified_thread_budget_preserves_existing_environment(monkeypatch):
    monkeypatch.setattr(common, 'SCPIPELINE_MAX_THREADS', '8')
    environment = {'OMP_NUM_THREADS': '2', 'OPENBLAS_NUM_THREADS': '4', 'MALLOC_ARENA_MAX': '1'}
    common.apply_thread_limits(environment)
    assert environment['OMP_NUM_THREADS'] == '2'
    assert environment['OPENBLAS_NUM_THREADS'] == '4'
    assert environment['MKL_NUM_THREADS'] == '8'
    assert environment['MALLOC_ARENA_MAX'] == '1'


@pytest.mark.parametrize('setting', ['SC_PIPELINE_THREADS', 'SC_PIPELINE_CONCURRENCY'])
def test_pipeline_resource_budget_must_be_positive(monkeypatch, setting):
    monkeypatch.setenv(setting, '0')
    with pytest.raises(ValidationError, match=setting):
        Settings()
