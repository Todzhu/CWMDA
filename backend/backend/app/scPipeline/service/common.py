from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from backend.core.path_conf import BASE_PATH
except ModuleNotFoundError:
    BASE_PATH = Path(__file__).resolve().parents[3]

PROJECT_ROOT = BASE_PATH.parent
SCPIPELINE_CONDA_ENV = os.environ.get('SCPIPELINE_CONDA_ENV', 'spRNA')
SCPIPELINE_WORKER_ENV = 'SCPIPELINE_WORKER'
SCPIPELINE_MAX_THREADS = os.environ.get('SCPIPELINE_MAX_THREADS', '8')


def apply_thread_limits(env: dict[str, str] | None = None, *, threads: int | None = None) -> dict[str, str]:
    target = os.environ if env is None else env
    for key in (
        'OMP_NUM_THREADS',
        'OPENBLAS_NUM_THREADS',
        'MKL_NUM_THREADS',
        'VECLIB_MAXIMUM_THREADS',
        'NUMEXPR_NUM_THREADS',
        'BLIS_NUM_THREADS',
        'NUMBA_NUM_THREADS',
    ):
        if threads is None:
            target.setdefault(key, SCPIPELINE_MAX_THREADS)
        else:
            target[key] = str(threads)
    target.setdefault('MALLOC_ARENA_MAX', '2')
    return target


class ScPipelineRunnerError(RuntimeError):
    """Raised when a scRNA pipeline step cannot be executed."""


@dataclass
class StepRunResult:
    result_data: dict[str, Any]
    result_path: str | None = None
