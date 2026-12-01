"""Process-group supervision, Linux resource limits, and cancellable execution.

Can be executed standalone as a child supervisor script:
    python process_control.py <cwd> <memory_bytes> <cpu_seconds> <cmd...>
"""

import os
import select
import signal
import subprocess
import sys
import tempfile
import time

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

try:
    import resource
except ImportError:  # pragma: no cover - Windows
    resource = None


class ProcessCancelledError(RuntimeError):
    """Raised after a cancellation request has stopped the process group."""


def terminate_process_group(process: subprocess.Popen[str], grace_seconds: float = 5.0) -> None:
    # The group leader can exit before its children, including after SIGTERM.
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        process.wait()
        return
    deadline = time.monotonic() + grace_seconds
    while time.monotonic() < deadline:
        process.poll()
        try:
            os.killpg(process.pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.05)
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def apply_process_resource_limits(
    process: subprocess.Popen[str],
    *,
    memory_limit_bytes: int = 0,
    cpu_limit_seconds: int = 0,
) -> None:
    """Apply Linux resource limits to an already-started child process."""
    if memory_limit_bytes <= 0 and cpu_limit_seconds <= 0:
        return
    if resource is None or not hasattr(resource, 'prlimit'):
        terminate_process_group(process)
        raise RuntimeError('当前平台不支持分析进程资源限制')
    try:
        if memory_limit_bytes > 0:
            _set_process_limit(process.pid, resource.RLIMIT_AS, memory_limit_bytes)
        if cpu_limit_seconds > 0:
            _set_process_limit(process.pid, resource.RLIMIT_CPU, cpu_limit_seconds)
    except Exception:
        terminate_process_group(process)
        raise


def _set_process_limit(pid: int, resource_type: int, requested_limit: int) -> None:
    _current_soft, current_hard = resource.prlimit(pid, resource_type)
    if current_hard == resource.RLIM_INFINITY:
        effective_limit = requested_limit
        effective_hard = requested_limit
    else:
        effective_limit = min(requested_limit, current_hard)
        effective_hard = current_hard
    resource.prlimit(pid, resource_type, (effective_limit, effective_hard))


def run_cancellable_process(
    command: Sequence[str],
    *,
    cwd: str | Path,
    timeout: float,
    should_cancel: Callable[[], bool] | None = None,
    poll_interval: float = 1.0,
    env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a process in its own session and cooperatively stop its whole group."""
    command_list = [str(part) for part in command]
    if env is None:
        from backend.common.execution.env import sanitized_subprocess_env

        process_env = sanitized_subprocess_env()
    else:
        process_env = dict(env)
    process = subprocess.Popen(
        command_list,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding='utf-8',
        errors='replace',
        cwd=str(cwd),
        env=process_env,
        start_new_session=True,
    )
    started = time.monotonic()
    interval = max(0.05, float(poll_interval))
    try:
        while True:
            if should_cancel is not None and should_cancel():
                terminate_process_group(process)
                process.communicate()
                raise ProcessCancelledError('任务已取消')

            remaining = float(timeout) - (time.monotonic() - started)
            if remaining <= 0:
                terminate_process_group(process)
                stdout, stderr = process.communicate()
                raise subprocess.TimeoutExpired(command_list, timeout, output=stdout, stderr=stderr)
            try:
                stdout, stderr = process.communicate(timeout=min(interval, remaining))
            except subprocess.TimeoutExpired:
                continue
            return subprocess.CompletedProcess(command_list, process.returncode, stdout, stderr)
    except BaseException:
        if process.poll() is None:
            terminate_process_group(process)
            process.communicate()
        raise


def supervise_analysis() -> int:
    """Run a command until it exits or its worker closes the control pipe."""
    directory, memory, cpu, *command = sys.argv[1:]
    with tempfile.TemporaryDirectory(prefix='analysis-process-') as temp:
        cidfile = Path(temp) / 'container.id'
        if command[:2] == ['docker', 'run']:
            command[2:2] = ['--cidfile', str(cidfile)]
        process = subprocess.Popen(command, cwd=directory, stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            apply_process_resource_limits(process, memory_limit_bytes=int(memory), cpu_limit_seconds=int(cpu))
            while process.poll() is None:
                readable, _, _ = select.select([sys.stdin], [], [], 0.25)
                if readable and not os.read(sys.stdin.fileno(), 1):
                    return 1
            return process.returncode
        finally:
            terminate_process_group(process)
            if cidfile.is_file() and (container_id := cidfile.read_text().strip()):
                subprocess.run(['docker', 'rm', '-f', container_id], check=True)


if __name__ == '__main__':
    sys.exit(supervise_analysis())
