import json
import os
import stat
import textwrap

from pathlib import Path

import pytest

from backend.app.reporting.service.process_control import ProcessCancelledError
from backend.app.reporting.single_cell_qc.discovery import FastqFileSnapshot, FastqPairSnapshot
from backend.app.reporting.single_cell_qc.fastp_runner import FastpRunner, FastpRunnerError


def write_fastq(path: Path, names: list[str], *, read: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='ascii') as handle:
        for name in names:
            handle.write(f'@{name} {read}:N:0:INDEX\nACGT\n+\nIIII\n')


def snapshot(path: Path, read: int) -> FastqFileSnapshot:
    info = path.stat()
    return FastqFileSnapshot(str(path), info.st_size, info.st_mtime_ns, read, 4)  # type: ignore[arg-type]


def pair(tmp_path: Path, lane: str, names: list[str]) -> FastqPairSnapshot:
    r1 = tmp_path / f'sample_{lane}_R1.fastq'
    r2 = tmp_path / f'sample_{lane}_R2.fastq'
    write_fastq(r1, names, read=1)
    write_fastq(r2, names, read=2)
    return FastqPairSnapshot(f'sample_{lane}_R{{read}}', lane, snapshot(r1, 1), snapshot(r2, 2))


def make_fake_fastp(tmp_path: Path, *, mode: str = 'success') -> Path:
    script = tmp_path / f'fake-fastp-{mode}.py'
    body = f'''\
#!/usr/bin/env python3
import json
import pathlib
import sys
import time

if '--version' in sys.argv:
    print('fastp 1.0-test')
    raise SystemExit(0)

def arg(name):
    return sys.argv[sys.argv.index(name) + 1]

mode = {mode!r}
if mode == 'fail':
    print('internal /mnt/secret/sample.fastq failure', file=sys.stderr)
    raise SystemExit(2)
if mode == 'timeout':
    time.sleep(5)

read_count = 0
for input_name in ('--in1', '--in2'):
    with open(arg(input_name), 'rb', buffering=0) as handle:
        read_count += sum(1 for line in handle if line.startswith(b'@'))
for output_name in ('--out1', '--out2'):
    with open(arg(output_name), 'wb', buffering=0):
        pass

json_path = pathlib.Path(arg('--json'))
if mode == 'invalid-json':
    json_path.write_text('not-json')
else:
    json_path.write_text(json.dumps({{'summary': {{'reads_seen': read_count}}}}))
'''
    script.write_text(textwrap.dedent(body), encoding='utf-8')
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return script


def test_builds_fixed_fastp_parameters_without_shell(tmp_path: Path) -> None:
    executable = make_fake_fastp(tmp_path)
    runner = FastpRunner(str(executable), threads=8)

    command = runner.build_command(Path('r1.fastq'), Path('r2.fastq'), Path('result.json'))

    assert command[0] == str(executable)
    assert '--qualified_quality_phred' in command
    assert command[command.index('--qualified_quality_phred') + 1] == '20'
    assert command[command.index('--unqualified_percent_limit') + 1] == '50'
    assert command[command.index('--n_base_limit') + 1] == '5'
    assert command[command.index('--length_required') + 1] == '15'
    assert '--detect_adapter_for_pe' in command
    assert '--correction' in command
    assert '--disable_trim_poly_g' in command
    assert command[command.index('--out1') + 1] == os.devnull
    assert command[command.index('--out2') + 1] == '/dev//null'


def test_runs_single_lane_and_atomically_publishes_json(tmp_path: Path) -> None:
    executable = make_fake_fastp(tmp_path)
    runner = FastpRunner(str(executable), timeout_seconds=5)
    output = tmp_path / 'output' / 'sample.json'

    result = runner.run_sample((pair(tmp_path, 'L001', ['a', 'b']),), output, tmp_path / 'work')

    assert result.json_path == output
    assert json.loads(output.read_text())['summary']['reads_seen'] == 4
    assert result.version == 'fastp 1.0-test'
    assert not list(tmp_path.rglob('*.tmp'))
    assert not list(tmp_path.rglob('*.fifo'))
    assert not list(tmp_path.rglob('*clean*.fastq'))


def test_streams_multiple_lanes_in_stable_pair_order(tmp_path: Path) -> None:
    executable = make_fake_fastp(tmp_path)
    runner = FastpRunner(str(executable), timeout_seconds=5)
    output = tmp_path / 'sample.json'
    pairs = (
        pair(tmp_path / 'lane1', 'L001', ['a']),
        pair(tmp_path / 'lane2', 'L002', ['b', 'c']),
    )

    runner.run_sample(pairs, output, tmp_path / 'work')

    assert json.loads(output.read_text())['summary']['reads_seen'] == 6
    assert not list((tmp_path / 'work').glob('*.fifo'))


@pytest.mark.parametrize(
    ('mode', 'message'),
    [
        ('fail', '执行失败'),
        ('invalid-json', '格式无效'),
        ('timeout', '运行超时'),
    ],
)
def test_fails_without_publishing_partial_json(tmp_path: Path, mode: str, message: str) -> None:
    executable = make_fake_fastp(tmp_path, mode=mode)
    runner = FastpRunner(str(executable), timeout_seconds=1)
    output = tmp_path / 'sample.json'

    with pytest.raises(FastpRunnerError, match=message):
        runner.run_sample((pair(tmp_path, 'L001', ['a']),), output, tmp_path / 'work')

    assert not output.exists()
    assert not list(tmp_path.rglob('*.tmp'))
    assert not list(tmp_path.rglob('*.fifo'))


def test_cancellation_does_not_publish_partial_json_or_leave_fifos(tmp_path: Path) -> None:
    executable = make_fake_fastp(tmp_path, mode='timeout')
    runner = FastpRunner(str(executable), timeout_seconds=30)
    output = tmp_path / 'sample.json'
    pairs = (
        pair(tmp_path / 'lane1', 'L001', ['a']),
        pair(tmp_path / 'lane2', 'L002', ['b']),
    )

    with pytest.raises(ProcessCancelledError):
        runner.run_sample(
            pairs,
            output,
            tmp_path / 'work',
            should_cancel=lambda: True,
        )

    assert not output.exists()
    assert not list(tmp_path.rglob('*.tmp'))
    assert not list(tmp_path.rglob('*.fifo'))


def test_version_failure_is_user_safe(tmp_path: Path) -> None:
    runner = FastpRunner(str(tmp_path / 'missing-fastp'))

    with pytest.raises(FastpRunnerError, match='fastp 不可用') as error:
        runner.version()

    assert str(tmp_path) not in str(error.value)
