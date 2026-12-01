"""Backward-compatible shim; canonical implementation lives in backend.common.execution.process_control."""

import importlib.util
import sys
from pathlib import Path

if __name__ == '__main__':
    _target = Path(__file__).resolve().parents[3] / 'common' / 'execution' / 'process_control.py'
    _spec = importlib.util.spec_from_file_location('_fba_process_control', _target)
    assert _spec is not None and _spec.loader is not None
    _mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    sys.exit(_mod.supervise_analysis())

from backend.common.execution.process_control import (
    ProcessCancelledError,
    _set_process_limit,
    apply_process_resource_limits,
    resource,
    run_cancellable_process,
    supervise_analysis,
    terminate_process_group,
)

__all__ = [
    'ProcessCancelledError',
    '_set_process_limit',
    'apply_process_resource_limits',
    'resource',
    'run_cancellable_process',
    'supervise_analysis',
    'terminate_process_group',
]
