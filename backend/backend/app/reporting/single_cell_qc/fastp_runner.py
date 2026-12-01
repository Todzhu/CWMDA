import gzip
import json
import os
import shutil
import subprocess
import threading
import uuid

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from backend.app.reporting.single_cell_qc.discovery import FastqPairSnapshot
from backend.common.execution.process_control import run_cancellable_process


class FastpRunnerError(RuntimeError):
    """Internal fastp execution error with a user-safe message."""


@dataclass(frozen=True, slots=True)
class FastpRunResult:
    json_path: Path
    version: str
    command: tuple[str, ...]
    stdout: str
    stderr: str


class _StreamProducer(threading.Thread):
    def __init__(self, sources: tuple[Path, ...], fifo: Path) -> None:
        super().__init__(daemon=True)
        self.sources = sources
        self.fifo = fifo
        self.error: Exception | None = None

    @staticmethod
    def _open_source(path: Path) -> BinaryIO:
        if path.name.lower().endswith('.gz'):
            return gzip.open(path, 'rb')
        return path.open('rb')

    def run(self) -> None:
        try:
            with self.fifo.open('wb', buffering=0) as sink:
                for source_path in self.sources:
                    with self._open_source(source_path) as source:
                        shutil.copyfileobj(source, sink, length=1024 * 1024)
        except Exception as exc:  # pragma: no cover - surfaced deterministically by the parent
            self.error = exc


class FastpRunner:
    def __init__(self, executable: str = 'fastp', threads: int = 8, timeout_seconds: int = 86_400) -> None:
        self.executable = executable
        self.threads = max(1, int(threads))
        self.timeout_seconds = max(1, int(timeout_seconds))

    def version(self, should_cancel: Callable[[], bool] | None = None) -> str:
        cached = getattr(self, '_cached_version', None)
        if cached:
            return cached
        try:
            result = run_cancellable_process(
                [self.executable, '--version'],
                cwd=Path.cwd(),
                timeout=30,
                should_cancel=should_cancel,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise FastpRunnerError('fastp 不可用，请联系管理员检查运行环境') from exc
        version_text = (result.stdout or result.stderr or '').strip()
        if result.returncode != 0 or not version_text:
            raise FastpRunnerError('fastp 版本检查失败，请联系管理员')
        resolved = version_text.splitlines()[0][:200]
        self._cached_version = resolved
        return resolved

    def build_command(
        self,
        r1_input: Path,
        r2_input: Path,
        json_output: Path,
        r1_output: Path | None = None,
        r2_output: Path | None = None,
    ) -> tuple[str, ...]:
        # fastp rejects identical output strings. Both spellings resolve to the
        # same Unix null device while satisfying its paired-output guard.
        null_output_2 = f'{os.path.dirname(os.devnull)}//{os.path.basename(os.devnull)}'
        return (
            self.executable,
            '--in1',
            str(r1_input),
            '--in2',
            str(r2_input),
            '--out1',
            str(r1_output or os.devnull),
            '--out2',
            str(r2_output) if r2_output is not None else null_output_2,
            '--json',
            str(json_output),
            '--html',
            os.devnull,
            '--qualified_quality_phred',
            '20',
            '--unqualified_percent_limit',
            '50',
            '--n_base_limit',
            '5',
            '--length_required',
            '15',
            '--detect_adapter_for_pe',
            '--correction',
            '--disable_trim_poly_g',
            '--thread',
            str(self.threads),
        )

    @staticmethod
    def _safe_excerpt(value: str, limit: int = 8_000) -> str:
        return str(value or '')[-limit:]

    @staticmethod
    def _validate_json(path: Path) -> None:
        if not path.is_file() or path.stat().st_size == 0:
            raise FastpRunnerError('fastp 未生成有效的质控结果')
        try:
            payload = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise FastpRunnerError('fastp 质控结果格式无效') from exc
        if not isinstance(payload, dict) or not isinstance(payload.get('summary'), dict):
            raise FastpRunnerError('fastp 质控结果缺少 summary 数据')

    def run_sample(
        self,
        pairs: tuple[FastqPairSnapshot, ...],
        output_json: str | Path,
        work_dir: str | Path,
        should_cancel: Callable[[], bool] | None = None,
    ) -> FastpRunResult:
        if not pairs:
            raise FastpRunnerError('样本没有可运行的 FASTQ 配对')
        output_path = Path(output_json)
        work_path = Path(work_dir)
        work_path.mkdir(parents=True, exist_ok=True)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        temp_json = output_path.with_name(f'.{output_path.name}.{uuid.uuid4().hex}.tmp')
        producers: tuple[_StreamProducer, ...] = ()
        fifo_paths: list[Path] = []

        run_token = uuid.uuid4().hex

        if len(pairs) == 1:
            r1_input = Path(pairs[0].r1.path)
            r2_input = Path(pairs[0].r2.path)
        else:
            r1_input = work_path / f'fastp-{run_token}-R1.fifo'
            r2_input = work_path / f'fastp-{run_token}-R2.fifo'
            os.mkfifo(r1_input, mode=0o600)
            os.mkfifo(r2_input, mode=0o600)
            fifo_paths.extend((r1_input, r2_input))
            producers = (
                _StreamProducer(tuple(Path(pair.r1.path) for pair in pairs), r1_input),
                _StreamProducer(tuple(Path(pair.r2.path) for pair in pairs), r2_input),
            )

        command = self.build_command(r1_input, r2_input, temp_json)
        try:
            for producer in producers:
                producer.start()
            try:
                result = run_cancellable_process(
                    command,
                    cwd=str(work_path),
                    timeout=self.timeout_seconds,
                    should_cancel=should_cancel,
                )
            except subprocess.TimeoutExpired as exc:
                raise FastpRunnerError('fastp 样本质控运行超时') from exc
            finally:
                # A cancelled consumer may exit before opening a FIFO, leaving
                # a producer blocked in open(). Brief read guards unblock it;
                # closing them then surfaces BrokenPipe to a large writer.
                read_guards = [os.open(path, os.O_RDONLY | os.O_NONBLOCK) for path in fifo_paths]
                for producer in producers:
                    producer.join(timeout=0.1)
                for guard in read_guards:
                    os.close(guard)
                for producer in producers:
                    if producer.is_alive():
                        producer.join(timeout=30)

            producer_error = next((producer.error for producer in producers if producer.error is not None), None)
            if producer_error is not None:
                raise FastpRunnerError('多 lane FASTQ 流式读取失败') from producer_error
            if any(producer.is_alive() for producer in producers):
                raise FastpRunnerError('多 lane FASTQ 输入流未正常结束')
            if result.returncode != 0:
                raise FastpRunnerError('fastp 样本质控执行失败')
            self._validate_json(temp_json)
            os.replace(temp_json, output_path)
            return FastpRunResult(
                json_path=output_path,
                version=self.version(should_cancel),
                command=command,
                stdout=self._safe_excerpt(result.stdout),
                stderr=self._safe_excerpt(result.stderr),
            )
        finally:
            temp_json.unlink(missing_ok=True)
            for fifo_path in fifo_paths:
                fifo_path.unlink(missing_ok=True)
