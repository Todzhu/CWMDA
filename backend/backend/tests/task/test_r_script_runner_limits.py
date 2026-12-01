import os
import subprocess
from types import SimpleNamespace

import pytest

from backend.app.task.tasks.r_script_runner import _bounded_script_timeout, build_command
from backend.core.conf import settings


def test_docker_analysis_command_contains_resource_limits() -> None:
    tool = SimpleNamespace(
        env_type='docker',
        env_config={'image': 'analysis:latest', 'volumes': []},
        runner_type='python',
    )

    command = build_command(
        tool,
        '/tools/run.py',
        {'input': '/data/input.csv'},
        {},
        '/data/output',
    )

    assert command[:3] == ['docker', 'run', '--rm']
    assert command[command.index('--memory') + 1] == settings.ANALYSIS_DOCKER_MEMORY_LIMIT
    assert command[command.index('--cpus') + 1] == str(settings.ANALYSIS_DOCKER_CPU_LIMIT)


def test_tool_timeout_cannot_exceed_platform_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        'backend.app.task.tasks.r_script_runner.settings.ANALYSIS_TASK_RUNNING_TIMEOUT_SECONDS',
        120,
    )
    tool = SimpleNamespace(is_long_running=True, env_config={'timeout': 9999})

    assert _bounded_script_timeout(tool) == 120


def test_conda_uses_target_r_even_if_worker_r_is_first_on_path(tmp_path):
    prefix = tmp_path / 'r environment'
    (prefix / 'bin').mkdir(parents=True)
    rscript = prefix / 'bin' / 'Rscript'
    rscript.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
    rscript.chmod(0o755)
    tool = SimpleNamespace(env_type='conda', env_config={'env_name': 'rpy'}, runner_type='r_script')
    script = '/tools/with spaces.R'
    cmd = build_command(tool, script, {}, {}, '/work/out dir')
    assert cmd[:4] == ['conda', 'run', '-n', 'rpy']
    stdout = subprocess.check_output(cmd[4:], env={**os.environ, 'CONDA_PREFIX': str(prefix)}, text=True)
    assert stdout.splitlines() == [script, '--outdir', '/work/out dir']
