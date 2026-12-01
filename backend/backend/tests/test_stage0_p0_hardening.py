import sys

from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.app.reporting.service import process_control
from backend.app.scPipeline.service.report import ReportMixin
from backend.app.task.tasks import r_script_runner
from backend.core.conf import Settings
from backend.utils.process_env import sanitized_subprocess_env


def test_sanitized_subprocess_env_strips_backend_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv('DATABASE_PASSWORD', 'db-secret')
    monkeypatch.setenv('REDIS_PASSWORD', 'redis-secret')
    monkeypatch.setenv('LIMS_DB_PASSWORD', 'lims-secret')
    monkeypatch.setenv('EMAIL_PASSWORD', 'smtp-secret')
    monkeypatch.setenv('OAUTH2_GITHUB_CLIENT_SECRET', 'oauth-secret')
    monkeypatch.setenv('SINGLECELL_LAB_PROXY_TOKEN_FILE', '/secret/key')
    monkeypatch.setenv('TOKEN_SECRET_KEY', 'jwt-secret')
    monkeypatch.setenv('SCPIPELINE_THREADS', '8')

    clean = sanitized_subprocess_env(single_thread=True)

    for leaked in (
        'DATABASE_PASSWORD',
        'REDIS_PASSWORD',
        'LIMS_DB_PASSWORD',
        'EMAIL_PASSWORD',
        'OAUTH2_GITHUB_CLIENT_SECRET',
        'SINGLECELL_LAB_PROXY_TOKEN_FILE',
        'TOKEN_SECRET_KEY',
    ):
        assert leaked not in clean
    assert clean['SCPIPELINE_THREADS'] == '8'
    assert clean['OMP_NUM_THREADS'] == '1'


def test_run_cancellable_process_strips_secrets_by_default(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv('DATABASE_PASSWORD', 'should-not-leak')
    monkeypatch.setenv('LIMS_DB_PASSWORD', 'should-not-leak')

    completed = process_control.run_cancellable_process(
        [
            sys.executable,
            '-c',
            'import os; print(os.environ.get("DATABASE_PASSWORD", ""), os.environ.get("LIMS_DB_PASSWORD", ""))',
        ],
        cwd=tmp_path,
        timeout=10,
    )

    assert completed.returncode == 0
    assert completed.stdout.strip() == ''


def test_sc_pipeline_r_render_env_strips_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv('DATABASE_PASSWORD', 'db-secret')
    monkeypatch.setenv('TOKEN_SECRET_KEY', 'jwt-secret')

    env = ReportMixin._r_render_env()

    assert 'DATABASE_PASSWORD' not in env
    assert 'TOKEN_SECRET_KEY' not in env


def test_docker_mounts_inputs_and_scripts_read_only_and_supports_legacy_bind_paths(tmp_path: Path) -> None:
    user_root = tmp_path / 'median' / '7'
    user_root.mkdir(parents=True)
    input_file = user_root / 'counts.csv'
    input_file.write_text('a,b\n1,2\n', encoding='utf-8')
    script_dir = tmp_path / 'tools' / 'bulk' / 'scripts'
    script_dir.mkdir(parents=True)
    script = script_dir / 'run.R'
    script.write_text('cat("ok")\n', encoding='utf-8')
    output_dir = user_root / 'tasks' / 't1'
    output_dir.mkdir(parents=True)
    inline_input = output_dir / 'inline.csv'
    inline_input.write_text('x\n1\n', encoding='utf-8')

    tool = SimpleNamespace(
        env_type='docker',
        runner_type='r_script',
        env_config={
            'image': 'rocker/r-ver:4.3',
            'bind_paths': ['/opt/ref:/opt/ref:ro'],
        },
        input_schema=None,
        param_schema=None,
    )

    cmd = r_script_runner.build_command(
        tool,
        str(script),
        {'input': str(input_file), 'inline': str(inline_input)},
        {},
        str(output_dir),
    )

    # Exact input file is mounted read-only; parent user_root is NEVER mounted
    assert f'{input_file.resolve()}:{input_file.resolve()}:ro' in cmd
    assert f'{user_root.resolve()}:{user_root.resolve()}' not in cmd
    assert f'{user_root.resolve()}:{user_root.resolve()}:ro' not in cmd
    # Script directory is read-only; output directory is read-write
    assert f'{script_dir.resolve()}:{script_dir.resolve()}:ro' in cmd
    assert f'{output_dir.resolve()}:{output_dir.resolve()}' in cmd
    # Legacy bind_paths key is honored for Docker tools
    assert '/opt/ref:/opt/ref:ro' in cmd


@pytest.mark.parametrize(
    'bad_option',
    ['--privileged', '--cap-add=SYS_ADMIN', '--net=host', '--pid=host', '-v', '--mount=type=bind,src=/,dst=/host'],
)
def test_docker_rejects_dangerous_options(tmp_path: Path, bad_option: str) -> None:
    tool = SimpleNamespace(
        env_type='docker',
        runner_type='python',
        env_config={'image': 'python:3.11', 'docker_options': [bad_option]},
        input_schema=None,
        param_schema=None,
    )

    with pytest.raises(ValueError, match='不允许使用高危 Docker 参数'):
        r_script_runner.build_command(tool, '/tools/run.py', {}, {}, str(tmp_path))


def test_prod_environment_does_not_force_rabbitmq_or_grafana() -> None:
    values = Settings.check_env({'ENVIRONMENT': 'prod'})

    assert values['FASTAPI_OPENAPI_URL'] is None
    assert values['FASTAPI_STATIC_FILES'] is False
    assert 'CELERY_BROKER' not in values
    assert 'GRAFANA_METRICS_ENABLE' not in values
