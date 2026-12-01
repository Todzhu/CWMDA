import asyncio
from pathlib import Path
import threading

from backend.app.scPipeline.api.v1 import sc_pipeline
from backend.app.scPipeline.service.source_project_service import SourceProjectService


class TmpSourceProjectService(SourceProjectService):
    def __init__(self, data_root: Path) -> None:
        self._data_root = data_root

    @property
    def data_root(self) -> Path:
        return self._data_root


def write_10x_matrix_files(matrix_dir: Path) -> None:
    matrix_dir.mkdir(parents=True)
    for filename in ('barcodes.tsv.gz', 'features.tsv.gz', 'matrix.mtx.gz'):
        (matrix_dir / filename).write_text('', encoding='utf-8')


def test_inspect_project_skips_non_sample_directories(tmp_path: Path) -> None:
    project_dir = tmp_path / 'SC2603192322'
    write_10x_matrix_files(project_dir / 'NMLN1A' / 'outs' / 'filtered_feature_bc_matrix')
    (project_dir / '原样本名分析结果' / 'NMLN2A' / 'outs' / 'filtered_feature_bc_matrix').mkdir(parents=True)

    project = TmpSourceProjectService(tmp_path).inspect_project('SC2603192322', platform='10x')

    assert project['valid'] is True
    assert project['sample_count'] == 1
    assert project['valid_sample_count'] == 1
    assert [sample['sample'] for sample in project['samples']] == ['NMLN1A']


def test_inspect_project_still_fails_when_no_valid_samples(tmp_path: Path) -> None:
    project_dir = tmp_path / 'SC2603192322'
    (project_dir / '原样本名分析结果' / 'NMLN2A' / 'outs' / 'filtered_feature_bc_matrix').mkdir(parents=True)

    project = TmpSourceProjectService(tmp_path).inspect_project('SC2603192322', platform='10x')

    assert project['valid'] is False
    assert project['sample_count'] == 0
    assert project['samples'] == []


def test_list_source_projects_does_not_block_event_loop(monkeypatch) -> None:
    scan_started = threading.Event()
    release_scan = threading.Event()

    def blocking_scan(keyword: str | None, limit: int) -> list[dict]:
        scan_started.set()
        assert release_scan.wait(timeout=1)
        return []

    monkeypatch.setattr(
        sc_pipeline.source_project_service,
        'list_projects',
        blocking_scan,
    )

    async def run_scenario() -> None:
        request_task = asyncio.create_task(
            sc_pipeline.list_source_projects(keyword=None, limit=20)
        )
        try:
            started = await asyncio.wait_for(
                asyncio.to_thread(scan_started.wait, 1),
                timeout=1,
            )
            assert started is True
            await asyncio.wait_for(asyncio.sleep(0), timeout=0.1)
        finally:
            release_scan.set()
            await request_task

    asyncio.run(run_scenario())
