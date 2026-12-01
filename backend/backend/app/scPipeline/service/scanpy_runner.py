from __future__ import annotations

import argparse
import json
import math
import numbers
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import types
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

os.environ.setdefault('MPLBACKEND', 'Agg')

_PROJECT_ROOT = Path(__file__).resolve().parents[4]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

if not __package__:
    for _pkg_name, _pkg_dir in (
        ('backend', _PROJECT_ROOT / 'backend'),
        ('backend.app', _PROJECT_ROOT / 'backend' / 'app'),
        ('backend.app.scPipeline', _PROJECT_ROOT / 'backend' / 'app' / 'scPipeline'),
        ('backend.app.scPipeline.service', _PROJECT_ROOT / 'backend' / 'app' / 'scPipeline' / 'service'),
    ):
        if _pkg_name not in sys.modules:
            _mod = types.ModuleType(_pkg_name)
            _mod.__path__ = [str(_pkg_dir)]
            sys.modules[_pkg_name] = _mod
    __package__ = 'backend.app.scPipeline.service'
    sys.modules['backend.app.scPipeline.service.scanpy_runner'] = sys.modules[__name__]

if TYPE_CHECKING:
    from backend.app.scPipeline.model import ScPipeline

from backend.app.scPipeline.service.annotation import CellAnnotationMixin
from backend.app.scPipeline.service.common import (
    BASE_PATH,
    SCPIPELINE_CONDA_ENV,
    SCPIPELINE_WORKER_ENV,
    ScPipelineRunnerError,
    StepRunResult,
    apply_thread_limits,
)
from backend.app.scPipeline.service.io import PipelineIOMixin
from backend.app.scPipeline.service.report import ReportMixin
from backend.app.scPipeline.service.steps import ScanpyAnalysisStepsMixin

apply_thread_limits()


class ScanpyPipelineRunner(ScanpyAnalysisStepsMixin, ReportMixin, CellAnnotationMixin, PipelineIOMixin):
    """Execute scRNA-seq pipeline steps on backend storage."""

    step_dirs = {
        'data_load': '01-CellRanger',
        'data_qc': '02-Data_QC',
        'cell_filter': '03-Cell_filter',
        'cluster': '04-Dimension_reduction_cluster',
        'marker_gene': '05-Marker_gene_analysis',
        'cell_annotation': '06-Cell_type_annotation',
        'report': '07-Report',
    }

    def __init__(self, pipeline: ScPipeline | SimpleNamespace, user_id: int, *, output_root: Path | None = None, timeout_seconds: int | None = None, execution_lock_fd: int | None = None) -> None:
        self.pipeline = pipeline
        self.user_id = user_id
        if output_root is not None:
            self.output_root = output_root
        else:
            from backend.app.scPipeline.service.output_manifest import current_output_root

            self.output_root = current_output_root(pipeline, user_id)
        self.timeout_seconds = timeout_seconds
        self.execution_lock_fd = execution_lock_fd
        self._run_logs: list[str] = []
        self._current_step_type: str | None = None

    def run_step(self, step_type: str, params: dict[str, Any]) -> StepRunResult:
        self.output_root.mkdir(parents=True, exist_ok=True)
        if os.environ.get(SCPIPELINE_WORKER_ENV) == '1':
            return self._run_step_local(step_type, params)
        return self._run_step_in_conda(step_type, params)

    def _run_step_local(self, step_type: str, params: dict[str, Any]) -> StepRunResult:
        self._run_logs = []
        self._current_step_type = step_type
        self._live_log_path(step_type).unlink(missing_ok=True)
        try:
            self._log(f'进入 scPipeline worker：step={step_type}, conda_env={SCPIPELINE_CONDA_ENV}')
            runners = {
                'data_load': self.run_data_load,
                'cell_filter': self.run_cell_filter,
                'cluster': self.run_cluster,
                'marker_gene': self.run_marker_gene,
                'cell_annotation': self.run_cell_annotation,
                'report': self.run_report,
            }
            runner = runners.get(step_type)
            if runner is None:
                raise ScPipelineRunnerError(f'Unsupported scPipeline step: {step_type}')
            result = runner(params)
            self._log(f'步骤 {step_type} 执行完成')
            result.result_data['logs'] = self._logs(step_type)
            return result
        except Exception as exc:
            self._log(f'步骤 {step_type} 执行失败：{exc}')
            raise
        finally:
            self._current_step_type = None

    def _run_step_in_conda(self, step_type: str, params: dict[str, Any]) -> StepRunResult:
        context_path = self.output_root / '.worker_context.json'
        result_path = self.output_root / '.worker_result.json'
        context_path.write_text(
            json.dumps(
                {
                    'pipeline': {
                        'id': self.pipeline.id,
                        'name': self.pipeline.name,
                        'species': self.pipeline.species,
                        'metadata_json': self.pipeline.metadata_json or {},
                    },
                    'user_id': self.user_id,
                    'output_root': str(self.output_root),
                    'step_type': step_type,
                    'params': params,
                },
                ensure_ascii=False,
            ),
            encoding='utf-8',
        )
        result_path.unlink(missing_ok=True)
        self._live_log_path(step_type).unlink(missing_ok=True)
        if self.execution_lock_fd is not None and not self._conda_python_executable():
            raise ScPipelineRunnerError('任务恢复锁需要直接的科学 Python 路径，请设置 SCPIPELINE_PYTHON_EXE')
        command = self._worker_command(context_path, result_path)
        from backend.utils.process_env import sanitized_subprocess_env

        worker_env = sanitized_subprocess_env()
        worker_env.pop(SCPIPELINE_WORKER_ENV, None)
        from backend.core.conf import settings

        apply_thread_limits(worker_env, threads=settings.SC_PIPELINE_THREADS)
        rds_rscript = (settings.SC_PIPELINE_RDS_RSCRIPT_BIN or settings.SC_QC_RSCRIPT_BIN or '').strip()
        if rds_rscript:
            worker_env.setdefault('SCPIPELINE_RDS_RSCRIPT_EXE', rds_rscript)
        if settings.MEDIAN_DIR:
            worker_env.setdefault('MEDIAN_DIR', settings.MEDIAN_DIR)
        from backend.common.execution.process_control import terminate_process_group

        parent_pipe_r, parent_pipe_w = os.pipe()
        worker_env['SCPIPELINE_PARENT_PIPE_FD'] = str(parent_pipe_r)
        pass_fds: list[int] = [parent_pipe_r]
        if self.execution_lock_fd is not None:
            pass_fds.append(self.execution_lock_fd)

        # Own session so that a timeout or interruption also stops all child processes.
        try:
            process = subprocess.Popen(
                command,
                cwd=str(BASE_PATH.parent),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=worker_env,
                start_new_session=True,
                pass_fds=tuple(pass_fds),
            )
        except BaseException:
            os.close(parent_pipe_r)
            os.close(parent_pipe_w)
            raise
        os.close(parent_pipe_r)

        previous_sigterm = None
        installed_sigterm = False
        if threading.current_thread() is threading.main_thread():
            def _handle_sigterm(signum, _frame):
                raise SystemExit(128 + signum)

            previous_sigterm = signal.signal(signal.SIGTERM, _handle_sigterm)
            installed_sigterm = True
        try:
            try:
                stdout, stderr = process.communicate(timeout=self.timeout_seconds)
            except subprocess.TimeoutExpired:
                terminate_process_group(process)
                process.communicate()
                raise ScPipelineRunnerError(
                    f'步骤运行超过 {self.timeout_seconds} 秒，已终止分析进程；请检查数据规模或联系管理员调整超时设置'
                ) from None
            except BaseException:
                terminate_process_group(process)
                raise
        finally:
            if installed_sigterm:
                signal.signal(signal.SIGTERM, previous_sigterm)
            try:
                os.close(parent_pipe_w)
            except OSError:
                pass
        completed = subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
        if result_path.exists():
            payload = json.loads(result_path.read_text(encoding='utf-8'))
            if payload.get('ok'):
                return StepRunResult(result_data=payload['result_data'], result_path=payload.get('result_path'))
            detail = self._conda_error_detail(payload.get('error'), completed.stdout, completed.stderr)
            raise ScPipelineRunnerError(detail)
        if completed.returncode != 0:
            raise ScPipelineRunnerError(self._conda_error_detail(None, completed.stdout, completed.stderr))
        raise ScPipelineRunnerError('spRNA 环境执行完成但没有生成结果文件')

    @staticmethod
    def _conda_executable() -> str:
        configured = os.environ.get('SCPIPELINE_CONDA_EXE')
        if configured:
            return configured
        conda = shutil.which('conda')
        if conda:
            return conda
        fallback = Path.home() / 'mambaforge' / 'bin' / 'conda'
        if fallback.exists():
            return str(fallback)
        raise ScPipelineRunnerError('未找到 conda 命令，无法使用 spRNA 环境执行 scPipeline')

    @classmethod
    def _worker_command(cls, context_path: Path, result_path: Path) -> list[str]:
        script_path = str(Path(__file__).resolve())
        args = ['--context', str(context_path), '--result', str(result_path)]
        python_executable = cls._conda_python_executable()
        if python_executable:
            return [python_executable, script_path, *args]
        return [cls._conda_executable(), 'run', '-n', SCPIPELINE_CONDA_ENV, 'python', script_path, *args]

    @staticmethod
    def _conda_python_executable() -> str | None:
        configured = os.environ.get('SCPIPELINE_PYTHON_EXE')
        if configured:
            return configured
        candidates = [
            Path.home() / 'mambaforge' / 'envs' / SCPIPELINE_CONDA_ENV / 'bin' / 'python',
            Path.home() / 'miniforge3' / 'envs' / SCPIPELINE_CONDA_ENV / 'bin' / 'python',
            Path.home() / 'miniconda3' / 'envs' / SCPIPELINE_CONDA_ENV / 'bin' / 'python',
            Path.home() / 'anaconda3' / 'envs' / SCPIPELINE_CONDA_ENV / 'bin' / 'python',
        ]
        for candidate in candidates:
            if candidate.exists():
                return str(candidate)
        return None

    @staticmethod
    def _conda_error_detail(error: Any, stdout: str, stderr: str) -> str:
        parts = [str(error or f'{SCPIPELINE_CONDA_ENV} 环境执行失败').strip()]
        if stderr.strip():
            parts.append(f'stderr: {stderr.strip()}')
        if stdout.strip():
            parts.append(f'stdout: {stdout.strip()}')
        return _truncate_utf8_text('\n'.join(part for part in parts if part))

    @staticmethod
    def _scanpy():
        try:
            import scanpy as sc
            return sc
        except ModuleNotFoundError as exc:
            raise ScPipelineRunnerError('scPipeline 运行环境缺少 scanpy/anndata 等单细胞分析依赖，请检查 spRNA 环境') from exc

    @staticmethod
    def _pandas():
        import pandas as pd
        return pd

    @staticmethod
    def _numpy():
        import numpy as np
        return np

    @staticmethod
    def _pyplot():
        import matplotlib.pyplot as plt
        return plt

    @staticmethod
    def _scrublet():
        try:
            import scrublet
            return scrublet
        except ModuleNotFoundError as exc:
            raise ScPipelineRunnerError('scPipeline 运行环境缺少 scrublet，无法执行双细胞过滤，请检查 spRNA 环境') from exc


MAX_ERROR_DETAIL_BYTES = 16_000


def _truncate_utf8_text(text: str, max_bytes: int = MAX_ERROR_DETAIL_BYTES) -> str:
    raw = text.encode('utf-8', errors='replace')
    if len(raw) <= max_bytes:
        return text
    notice = f'\n... [输出过长，已截断，原始长度 {len(raw)} 字节] ...\n'
    notice_bytes = len(notice.encode('utf-8'))
    budget = max(256, max_bytes - notice_bytes)
    head_bytes = budget // 2
    tail_bytes = budget - head_bytes
    head = raw[:head_bytes].decode('utf-8', errors='ignore')
    tail = raw[-tail_bytes:].decode('utf-8', errors='ignore')
    return f'{head}{notice}{tail}'


def _sanitize_json_value(value: Any) -> Any:
    """Recursively convert non-finite floats and scalar wrappers to strict JSON values."""
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, numbers.Integral):
        return int(value)
    if isinstance(value, numbers.Real):
        as_float = float(value)
        return as_float if math.isfinite(as_float) else None
    if isinstance(value, dict):
        return {str(k): _sanitize_json_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize_json_value(item) for item in value]
    item_method = getattr(value, 'item', None)
    if callable(item_method):
        try:
            return _sanitize_json_value(item_method())
        except Exception:
            pass
    return value


def _start_parent_death_watcher(done_event: threading.Event) -> None:
    raw_fd = os.environ.get('SCPIPELINE_PARENT_PIPE_FD', '').strip()
    if not raw_fd:
        return
    try:
        pipe_fd = int(raw_fd)
    except ValueError:
        return
    if pipe_fd < 0:
        return

    def _watch() -> None:
        try:
            while os.read(pipe_fd, 64):
                pass
        except OSError:
            pass
        finally:
            try:
                os.close(pipe_fd)
            except OSError:
                pass
        if done_event.is_set():
            return
        try:
            os.killpg(os.getpgrp(), signal.SIGTERM)
        except ProcessLookupError:
            return
        time.sleep(2.0)
        if not done_event.is_set():
            try:
                os.killpg(os.getpgrp(), signal.SIGKILL)
            except ProcessLookupError:
                pass

    threading.Thread(target=_watch, name='scpipeline-parent-watcher', daemon=True).start()


def cleanup_pipeline_output(pipeline: ScPipeline, user_id: int) -> None:
    from backend.app.scPipeline.service.output_manifest import pipeline_output_root

    shutil.rmtree(pipeline_output_root(pipeline, user_id))


def _run_worker(context_path: Path, result_path: Path) -> int:
    os.environ[SCPIPELINE_WORKER_ENV] = '1'
    done_event = threading.Event()
    _start_parent_death_watcher(done_event)
    try:
        context = json.loads(context_path.read_text(encoding='utf-8'))
        pipeline = SimpleNamespace(**context['pipeline'])
        output_root = Path(context['output_root']) if context.get('output_root') else None
        runner = ScanpyPipelineRunner(pipeline, int(context['user_id']), output_root=output_root)
        result = runner._run_step_local(str(context['step_type']), context.get('params') or {})
        payload = _sanitize_json_value(
            {
                'ok': True,
                'result_data': result.result_data,
                'result_path': result.result_path,
            }
        )
        result_path.write_text(
            json.dumps(payload, ensure_ascii=False, allow_nan=False),
            encoding='utf-8',
        )
        return 0
    except Exception as exc:
        result_path.write_text(
            json.dumps({'ok': False, 'error': _truncate_utf8_text(str(exc))}, ensure_ascii=False, allow_nan=False),
            encoding='utf-8',
        )
        return 1
    finally:
        done_event.set()


def main() -> int:
    parser = argparse.ArgumentParser(description='Run scPipeline Scanpy step inside conda environment.')
    parser.add_argument('--context', required=True)
    parser.add_argument('--result', required=True)
    args = parser.parse_args()
    return _run_worker(Path(args.context), Path(args.result))


if __name__ == '__main__':
    sys.exit(main())
