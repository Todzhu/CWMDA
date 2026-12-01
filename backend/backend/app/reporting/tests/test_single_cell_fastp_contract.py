import gzip
from pathlib import Path

import pytest

from backend.app.reporting.single_cell_qc.discovery import FastqFileSnapshot, FastqPairSnapshot
from backend.app.reporting.single_cell_qc.fastp_result import load_fastp_result
from backend.app.reporting.single_cell_qc.fastp_runner import FastpRunner
from backend.core.conf import settings


def _write_fastq(path: Path, read: int) -> None:
    records = ''.join(
        f'@read-{index}/{read}\n{"ACGT" * 10}\n+\n{"I" * 40}\n'
        for index in range(100)
    )
    with gzip.open(path, 'wt', encoding='ascii') as handle:
        handle.write(records)


def test_fixed_fastp_runs_pe_without_clean_fastq(tmp_path: Path) -> None:
    executable = Path(settings.SC_QC_FASTP_BIN)
    if not executable.is_file():
        pytest.skip('fixed fastp executable is not installed')
    r1_path = tmp_path / 'sample_R1.fastq.gz'
    r2_path = tmp_path / 'sample_R2.fastq.gz'
    _write_fastq(r1_path, 1)
    _write_fastq(r2_path, 2)

    def snapshot(path: Path, read: int) -> FastqFileSnapshot:
        stat = path.stat()
        return FastqFileSnapshot(str(path), stat.st_size, stat.st_mtime_ns, read, 40)

    pair = FastqPairSnapshot('sample_{read}', None, snapshot(r1_path, 1), snapshot(r2_path, 2))
    result_path = tmp_path / 'sample.json'
    result = FastpRunner(str(executable), threads=2, timeout_seconds=60).run_sample(
        (pair,), result_path, tmp_path / 'work'
    )

    assert result.version == 'fastp 0.24.0'
    assert load_fastp_result(result_path)['raw']['reads'] == 200
    assert not list(tmp_path.glob('*clean*.fastq*'))
    assert not list(tmp_path.glob('*.html'))
