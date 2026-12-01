import subprocess
import sys
import time

from pathlib import Path

import pytest

from backend.common.execution import process_control
from backend.common.execution.process_control import (
    ProcessCancelledError,
    apply_process_resource_limits,
    run_cancellable_process,
)


def test_cancellation_terminates_process_and_returns_quickly(tmp_path: Path) -> None:
    terminated = tmp_path / 'terminated'
    script = tmp_path / 'wait.py'
    script.write_text(
        '\n'.join(
            [
                'import pathlib',
                'import signal',
                'import time',
                f"terminated = pathlib.Path({str(terminated)!r})",
                "signal.signal(signal.SIGTERM, lambda *_: (terminated.write_text('yes'), exit(0)))",
                'while True:',
                '    time.sleep(0.1)',
            ]
        ),
        encoding='utf-8',
    )
    checks = 0

    def should_cancel() -> bool:
        nonlocal checks
        checks += 1
        return checks >= 2

    started = time.monotonic()
    with pytest.raises(ProcessCancelledError):
        run_cancellable_process(
            [sys.executable, str(script)],
            cwd=tmp_path,
            timeout=30,
            should_cancel=should_cancel,
            poll_interval=0.1,
        )

    assert time.monotonic() - started < 3
    assert terminated.read_text(encoding='utf-8') == 'yes'


def test_timeout_preserves_subprocess_timeout_contract(tmp_path: Path) -> None:
    with pytest.raises(subprocess.TimeoutExpired):
        run_cancellable_process(
            [sys.executable, '-c', 'import time; time.sleep(5)'],
            cwd=tmp_path,
            timeout=0.1,
            poll_interval=0.05,
        )


def test_process_resource_limits_are_applied(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    class FakeResource:
        RLIMIT_AS = 1
        RLIMIT_CPU = 2
        RLIM_INFINITY = -1

        @staticmethod
        def prlimit(
            pid: int,
            resource_type: int,
            limits: tuple[int, int] | None = None,
        ) -> tuple[int, int] | None:
            if limits is None:
                return -1, -1
            calls.append((pid, resource_type, limits))
            return None

    monkeypatch.setattr(process_control, 'resource', FakeResource())
    process = type('Process', (), {'pid': 123})()

    apply_process_resource_limits(process, memory_limit_bytes=1024, cpu_limit_seconds=60)

    assert calls == [
        (123, FakeResource.RLIMIT_AS, (1024, 1024)),
        (123, FakeResource.RLIMIT_CPU, (60, 60)),
    ]
