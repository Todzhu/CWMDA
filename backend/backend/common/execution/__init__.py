"""Shared execution infrastructure: process supervision, locks, and env sanitization."""

from backend.common.execution.env import (
    SECRET_ENV_PREFIXES,
    SECRET_ENV_SUBSTRINGS,
    sanitized_subprocess_env,
)
from backend.common.execution.locks import (
    execution_lock,
    redis_lock,
    sync_redis_lock,
)
from backend.common.execution.process_control import (
    ProcessCancelledError,
    apply_process_resource_limits,
    run_cancellable_process,
    supervise_analysis,
    terminate_process_group,
)

__all__ = [
    'SECRET_ENV_PREFIXES',
    'SECRET_ENV_SUBSTRINGS',
    'ProcessCancelledError',
    'apply_process_resource_limits',
    'execution_lock',
    'redis_lock',
    'run_cancellable_process',
    'sanitized_subprocess_env',
    'supervise_analysis',
    'sync_redis_lock',
    'terminate_process_group',
]
