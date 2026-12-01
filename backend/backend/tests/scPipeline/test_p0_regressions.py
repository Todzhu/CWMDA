"""Regression tests for Phase 1 P0 fixes in scPipeline."""

from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.scPipeline.api.v1 import sc_pipeline as api
from backend.app.scPipeline.model import ScPipeline, ScPipelineStep
from backend.app.scPipeline.service.annotation import CellAnnotationMixin
from backend.app.scPipeline.service.download_cache import expired_run_versions
from backend.app.scPipeline.service.execution_state import (
    MAX_ERROR_MESSAGE_BYTES,
    fail_step,
    truncate_error_message,
)
from backend.app.scPipeline.service.io import PipelineIOMixin
from backend.app.scPipeline.service.scanpy_runner import (
    MAX_ERROR_DETAIL_BYTES,
    ScanpyPipelineRunner,
    _sanitize_json_value,
)
from backend.app.scPipeline.service.steps.marker import ScanpyMarkerStepMixin
from backend.app.task.tasks import sc_pipeline_runner as worker
from backend.common.execution.locks import execution_lock


# ---------------------------------------------------------------------------
# P0-1: Subprocess cancellation via SIGTERM & parent-death pipe
# ---------------------------------------------------------------------------


def test_sigterm_terminates_scientific_process_group_and_releases_lock(tmp_path):
    """Simulates Celery prefork revoke(terminate=True, signal='SIGTERM')."""
    root = tmp_path / 'project'
    root.mkdir()
    child_pid_file = tmp_path / 'grandchild.pid'
    ready_file = tmp_path / 'ready'
    project_repo = Path(__file__).resolve().parents[3]

    harness = f"""
import sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, {str(project_repo)!r})
from backend.common.execution.locks import execution_lock
from backend.app.scPipeline.service.scanpy_runner import ScanpyPipelineRunner

root = Path({str(root)!r})
child_pid_file = Path({str(child_pid_file)!r})
ready_file = Path({str(ready_file)!r})

ScanpyPipelineRunner._worker_command = classmethod(
    lambda cls, *_: ['bash', '-c', f'sleep 60 & echo $! > {{child_pid_file}}; touch {{ready_file}}; wait']
)
pipeline = SimpleNamespace(id=1, name='cancel-test', species='human', metadata_json={{}})
with execution_lock(root) as lock_fd:
    runner = ScanpyPipelineRunner(pipeline, 7, output_root=root / 'run', timeout_seconds=60, execution_lock_fd=lock_fd)
    runner.run_step('cluster', {{}})
"""
    proc = subprocess.Popen(
        [sys.executable, '-c', harness],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.monotonic() + 10.0
        while not ready_file.exists() and time.monotonic() < deadline:
            assert proc.poll() is None, f'harness exited prematurely: {proc.communicate()}'
            time.sleep(0.05)
        assert ready_file.exists(), 'grandchild never became ready'
        grandchild_pid = int(child_pid_file.read_text().strip())

        # Lock must currently be held by the running harness + child
        with pytest.raises(BlockingIOError):
            with execution_lock(root):
                pass

        # Send SIGTERM just like Celery revoke(terminate=True, signal='SIGTERM')
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=10.0)

        # Wait briefly for OS cleanup and assert grandchild is dead (no orphan)
        for _ in range(50):
            try:
                os.kill(grandchild_pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            os.kill(grandchild_pid, signal.SIGKILL)
            pytest.fail('grandchild survived SIGTERM cancellation')

        # Lock must be immediately re-acquirable without 409 deadlock
        with execution_lock(root):
            pass
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def test_parent_death_pipe_terminates_worker_process_group(tmp_path):
    """Simulates Celery worker SIGKILL/OOM closing the control pipe write end."""
    child_pid_file = tmp_path / 'worker_child.pid'
    ready_file = tmp_path / 'worker_ready'
    project_repo = Path(__file__).resolve().parents[3]
    pipe_r, pipe_w = os.pipe()

    worker_script = f"""
import os, subprocess, sys, threading, time
from pathlib import Path
sys.path.insert(0, {str(project_repo)!r})
from backend.app.scPipeline.service.scanpy_runner import _start_parent_death_watcher

done = threading.Event()
_start_parent_death_watcher(done)
child = subprocess.Popen(['sleep', '60'])
Path({str(child_pid_file)!r}).write_text(str(child.pid))
Path({str(ready_file)!r}).write_text('ok')
time.sleep(60)
"""
    env = {**os.environ, 'SCPIPELINE_PARENT_PIPE_FD': str(pipe_r)}
    proc = subprocess.Popen(
        [sys.executable, '-c', worker_script],
        env=env,
        start_new_session=True,
        pass_fds=(pipe_r,),
    )
    os.close(pipe_r)
    try:
        deadline = time.monotonic() + 10.0
        while not ready_file.exists() and time.monotonic() < deadline:
            assert proc.poll() is None
            time.sleep(0.05)
        assert ready_file.exists()
        child_pid = int(child_pid_file.read_text().strip())

        # Simulate parent death (SIGKILL/OOM closes all parent fds)
        os.close(pipe_w)
        pipe_w = -1
        proc.wait(timeout=10.0)

        for _ in range(50):
            try:
                os.kill(child_pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            os.kill(child_pid, signal.SIGKILL)
            pytest.fail('worker grandchild survived parent pipe close')
    finally:
        if pipe_w >= 0:
            os.close(pipe_w)
        if proc.poll() is None:
            proc.kill()
            proc.wait()


# ---------------------------------------------------------------------------
# P0-2: Symlink-safe GC in download_cache.py
# ---------------------------------------------------------------------------


def test_expired_run_versions_preserves_transitive_symlink_targets(tmp_path):
    runs = tmp_path / '.runs'
    # v1 owns real cluster output
    v1_cluster = runs / 'v1' / '04-Dimension_reduction_cluster'
    v1_cluster.mkdir(parents=True)
    (v1_cluster / 'cluster.h5ad').write_text('data')

    # v2 symlinks to v1 cluster and owns marker output
    v2 = runs / 'v2'
    v2_marker = v2 / '05-Marker_gene_analysis'
    v2_marker.mkdir(parents=True)
    (v2_marker / 'markers.xls').write_text('markers')
    (v2 / '04-Dimension_reduction_cluster').symlink_to(v1_cluster.resolve(), target_is_directory=True)

    # v3 (current active output_version) symlinks to v2 marker & v1 cluster
    v3 = runs / 'v3'
    v3.mkdir(parents=True)
    (v3 / '04-Dimension_reduction_cluster').symlink_to((v2 / '04-Dimension_reduction_cluster').resolve(), target_is_directory=True)
    (v3 / '05-Marker_gene_analysis').symlink_to(v2_marker.resolve(), target_is_directory=True)

    # Three failed retries with newer mtime than v1/v2
    for idx in range(1, 4):
        failed = runs / f'failed_{idx}'
        failed.mkdir(parents=True)
        (failed / 'partial.log').write_text('err')
        os.utime(failed, (1000 + idx * 10, 1000 + idx * 10))
    os.utime(runs / 'v1', (100, 100))
    os.utime(runs / 'v2', (200, 200))
    os.utime(runs / 'v3', (300, 300))

    expired = expired_run_versions(tmp_path, protected_versions={'v3'}, keep_recent=2)
    expired_names = {p.name for p in expired}
    assert 'v1' not in expired_names
    assert 'v2' not in expired_names
    assert 'v3' not in expired_names
    assert expired_names == {'failed_1'}


# ---------------------------------------------------------------------------
# P0-3: run_step downstream invalidation rolls back output_version
# ---------------------------------------------------------------------------


@pytest.fixture
def full_pipeline_db():
    engine = create_engine('sqlite:///:memory:')
    ScPipeline.__table__.create(engine)
    ScPipelineStep.__table__.create(engine)
    with Session(engine, expire_on_commit=False) as session:
        pipeline = ScPipeline(
            user_id=7,
            name='version-rollback',
            status='completed',
            current_step=6,
            metadata_json={
                'samples': [{'sample': 'S1', 'path': '/data/S1'}],
                'output_version': 'v5',
            },
        )
        pipeline.id = 1
        step_types = ['data_load', 'cell_filter', 'cluster', 'marker_gene', 'cell_annotation', 'report']
        for idx, st in enumerate(step_types):
            step = ScPipelineStep(
                pipeline_id=1,
                step_index=idx,
                step_type=st,
                status='completed',
                result_version=f'v{idx}',
                result_data={'ok': True},
            )
            step.id = idx + 1
            pipeline.steps.append(step)
        session.add(pipeline)
        session.commit()
        yield session, pipeline
    engine.dispose()


class _AsyncSessionAdapter:
    def __init__(self, session):
        self.session = session

    async def execute(self, statement):
        return self.session.execute(statement)

    async def commit(self):
        self.session.commit()

    async def rollback(self):
        self.session.rollback()

    async def refresh(self, instance):
        self.session.refresh(instance)


@pytest.mark.anyio
async def test_rerun_rolls_back_output_version_without_breaking_aux_plot(full_pipeline_db, tmp_path, monkeypatch):
    session, pipeline = full_pipeline_db
    monkeypatch.setattr(api, 'pipeline_output_root', lambda *_: tmp_path)
    monkeypatch.setattr(api.run_sc_pipeline_step, 'apply_async', Mock())
    db = _AsyncSessionAdapter(session)
    request = SimpleNamespace(user=SimpleNamespace(id=7))

    # Auxiliary plot must NOT roll back output_version
    await api.run_step(
        request, db, 1, 4,
        api.StepRunRequest(params={'annotation_action': 'plot_marker_expression', 'gene_expression_genes': ['CD3D']}),
    )
    assert pipeline.metadata_json['output_version'] == 'v5'
    # Reset status to simulate aux finished and updated output_version to v6
    pipeline.status = 'completed'
    pipeline.steps[4].status = 'completed'
    pipeline.steps[4].result_version = 'v6'
    pipeline.metadata_json = {**pipeline.metadata_json, 'output_version': 'v6'}
    session.commit()

    # Re-running auto annotation invalidates report -> output_version rolls back to step 3 (v3), NOT v6 (which had report)
    await api.run_step(
        request, db, 1, 4,
        api.StepRunRequest(params={'annotation_action': 'auto_annotation', 'database': 'PanglaoDB'}),
    )
    assert pipeline.metadata_json['output_version'] == 'v3'
    assert pipeline.steps[5].status == 'pending'
    assert pipeline.steps[5].result_version is None

    # Restore and test cluster re-run: keeps v2 for fast-path reuse while dropping downstream v3..v5
    pipeline.status = 'completed'
    pipeline.steps[4].status = 'completed'
    pipeline.steps[4].result_version = 'v4'
    pipeline.steps[5].status = 'completed'
    pipeline.steps[5].result_version = 'v5'
    pipeline.metadata_json = {**pipeline.metadata_json, 'output_version': 'v5'}
    session.commit()

    await api.run_step(request, db, 1, 2, api.StepRunRequest(params={'resolution': 0.8}))
    assert pipeline.metadata_json['output_version'] == 'v2'
    assert all(step.status == 'pending' and step.result_version is None for step in pipeline.steps[3:])


# ---------------------------------------------------------------------------
# P0-4: Short-lived DB sessions during compute + error truncation + Inf JSON
# ---------------------------------------------------------------------------


def test_worker_closes_db_session_during_compute_and_handles_finish_error(tmp_path, monkeypatch):
    engine = create_engine(f'sqlite:///{tmp_path / "worker.sqlite"}')
    ScPipeline.__table__.create(engine)
    ScPipelineStep.__table__.create(engine)
    with Session(engine, expire_on_commit=False) as seed:
        pipeline = ScPipeline(user_id=7, name='db-lifecycle', status='running', metadata_json={})
        pipeline.id = 1
        step = ScPipelineStep(
            pipeline_id=1, step_index=0, step_type='data_load',
            status='queued', task_id='job-1', params={},
        )
        step.id = 1
        pipeline.steps.append(step)
        seed.add(pipeline)
        seed.commit()

    active_sessions = {'count': 0}
    observed_during_compute = []

    @contextmanager
    def tracked_session():
        active_sessions['count'] += 1
        session = Session(engine, expire_on_commit=False)
        try:
            yield session
        finally:
            session.close()
            active_sessions['count'] -= 1

    def fake_run_step(_step_type, _params):
        observed_during_compute.append(active_sessions['count'])
        return SimpleNamespace(result_path='out.h5ad', result_data={'ok': True})

    monkeypatch.setattr(worker, 'sync_db_session', tracked_session)
    monkeypatch.setattr(worker, 'pipeline_output_root', lambda *_: tmp_path)
    monkeypatch.setattr(worker, 'prepare_output_run', lambda *_, **__: tmp_path / 'run')
    monkeypatch.setattr(worker, 'finalize_output_run', lambda *_, **__: None)
    monkeypatch.setattr(
        worker,
        'ScanpyPipelineRunner',
        lambda *_, **__: SimpleNamespace(run_step=fake_run_step, read_step_logs=lambda _: ['log']),
    )

    # First verify DB session is closed (count == 0) during compute and succeeds cleanly
    task = worker.run_sc_pipeline_step
    task.push_request(id='job-1', hostname='w1')
    try:
        res = task.run(1, 7, 0, {})
    finally:
        task.pop_request()
    assert res['status'] == 'completed'
    assert observed_during_compute == [0]

    # Now test that a failure inside finish_step does NOT leave the step stuck in 'running'
    with Session(engine, expire_on_commit=False) as db:
        step = db.get(ScPipelineStep, 1)
        step.status = 'queued'
        step.task_id = 'job-2'
        db.commit()

    monkeypatch.setattr(worker, 'finish_step', Mock(side_effect=RuntimeError('MySQL gone away')))
    task.push_request(id='job-2', hostname='w1')
    try:
        res2 = task.run(1, 7, 0, {})
    finally:
        task.pop_request()
    assert res2['status'] == 'error'
    assert '写入数据库失败' in res2['message']
    with Session(engine, expire_on_commit=False) as check:
        step_row = check.get(ScPipelineStep, 1)
        assert step_row.status == 'error'
    engine.dispose()


def test_oversized_error_messages_are_truncated_within_mysql_text_limit(full_pipeline_db):
    session, pipeline = full_pipeline_db
    step = pipeline.steps[0]
    step.status = 'running'
    step.task_id = 'huge-err-task'
    session.commit()

    huge = 'HEADER_ERR\n' + ('报错详情' * 25_000) + '\nTAIL_TRACEBACK'
    assert len(huge.encode('utf-8')) > 65_535

    detail = ScanpyPipelineRunner._conda_error_detail('boom', huge, huge)
    assert len(detail.encode('utf-8')) <= MAX_ERROR_DETAIL_BYTES
    assert 'boom' in detail
    assert 'TAIL_TRACEBACK' in detail

    truncated = truncate_error_message(huge)
    assert len(truncated.encode('utf-8')) <= MAX_ERROR_MESSAGE_BYTES
    assert 'HEADER_ERR' in truncated
    assert 'TAIL_TRACEBACK' in truncated

    outcome = fail_step(session, pipeline, step, 'huge-err-task', huge)
    assert outcome['status'] == 'error'
    assert len(step.error_message.encode('utf-8')) <= MAX_ERROR_MESSAGE_BYTES


def test_table_and_worker_json_sanitize_inf_and_nan():
    df = pd.DataFrame({
        'gene': ['A', 'B', 'C'],
        'logfc': [1.5, float('inf'), float('-inf')],
        'pval': [0.01, float('nan'), 0.05],
    })
    table = PipelineIOMixin()._table(df)
    assert table['data'][1]['logfc'] is None
    assert table['data'][1]['pval'] is None
    assert table['data'][2]['logfc'] is None
    json.dumps(table, allow_nan=False)

    sanitized = _sanitize_json_value({
        'pos_inf': float('inf'),
        'neg_inf': float('-inf'),
        'nan': float('nan'),
        'nested': [1, float('inf'), {'x': float('-inf')}],
    })
    assert sanitized == {'pos_inf': None, 'neg_inf': None, 'nan': None, 'nested': [1, None, {'x': None}]}
    json.dumps(sanitized, allow_nan=False)


# ---------------------------------------------------------------------------
# P0-5: marker.py excludes downregulated genes by default
# ---------------------------------------------------------------------------


def test_marker_step_excludes_downregulated_genes_by_default(tmp_path):
    df = pd.DataFrame({
        'names': ['UP_GENE', 'DOWN_GENE', 'LOW_PCT_GENE'],
        'logfoldchanges': [2.5, -3.2, 3.0],
        'pvals_adj': [0.001, 0.0001, 0.001],
        'pct_nz_group': [0.6, 0.7, 0.1],
    })

    class FakeNames:
        dtype = SimpleNamespace(names=('0',))

    fake_adata = SimpleNamespace(uns={'rank_genes_groups': {'names': FakeNames()}})

    class FakeSc:
        tl = SimpleNamespace(rank_genes_groups=lambda *_, **__: None)
        pl = SimpleNamespace(
            rank_genes_groups=lambda *_, **__: None,
            rank_genes_groups_violin=lambda *_, **__: None,
            rank_genes_groups_dotplot=lambda *_, **__: None,
            rank_genes_groups_heatmap=lambda *_, **__: None,
        )
        get = SimpleNamespace(rank_genes_groups_df=lambda *_, **__: df.copy())

    class FakePlt:
        @staticmethod
        def close(_arg):
            pass

    class DummyRunner(ScanpyMarkerStepMixin, PipelineIOMixin):
        def __init__(self, out_dir):
            self._out = out_dir
            self.pipeline = SimpleNamespace(id=1)
            self.output_root = out_dir.parent
            self._run_logs = []
            self._current_step_type = None

        _scanpy = lambda self: FakeSc()
        _pandas = staticmethod(lambda: pd)
        _pyplot = lambda self: FakePlt()
        _read_h5ad = lambda self, _path: fake_adata
        _step_dir = lambda self, _step: self._out
        _cluster_key = lambda self, _p, _a: 'leiden_0.5'
        _save_fig = lambda self, *_, **__: None

    out_dir = tmp_path / '05-Marker_gene_analysis'
    out_dir.mkdir()
    runner = DummyRunner(out_dir)

    res_default = runner.run_marker_gene({'logfc': 1.0, 'fdr': 0.05, 'pct': 0.25})
    assert res_default.result_data['stats']['marker_count'] == 1
    assert [row['Symbol'] for row in res_default.result_data['tables']['top_markers']['data']] == ['UP_GENE']

    res_both = runner.run_marker_gene({'logfc': 1.0, 'fdr': 0.05, 'pct': 0.25, 'only_pos': False})
    assert res_both.result_data['stats']['marker_count'] == 2
    assert {row['Symbol'] for row in res_both.result_data['tables']['top_markers']['data']} == {'UP_GENE', 'DOWN_GENE'}


# ---------------------------------------------------------------------------
# P0-6: marker_dict.txt curated biological symbol checks
# ---------------------------------------------------------------------------


def test_marker_dict_has_valid_species_symbols_and_no_mhc2_in_neutrophil():
    human = {row['cell_type']: set(row['markers']) for row in CellAnnotationMixin.load_marker_dict('human')}
    mouse = {row['cell_type']: set(row['markers']) for row in CellAnnotationMixin.load_marker_dict('mouse')}

    # Human invalid/mouse-only genes removed
    assert 'FCGR3' not in human['NK Cell']
    assert 'FCGR3A' in human['NK Cell']
    assert 'SIGLECH' not in human['pDC']
    assert 'CD209A' not in human['pDC']
    assert {'LILRA4', 'CLEC4C'} <= human['pDC']
    assert 'CLEC4C' not in human['DC']

    # Neutrophil must not contain MHC-II markers
    assert 'HLA-DRA' not in human['Neutrophil']
    assert 'H2-Aa' not in mouse['Neutrophil']

    # Mouse pDC present and no 1-gene mouse marker sets
    assert 'pDC' in mouse
    assert {'Siglech', 'Bst2'} <= mouse['pDC']
    for cell_type, genes in (*human.items(), *mouse.items()):
        assert len(genes) >= 2, f'{cell_type} has fewer than 2 marker genes: {genes}'
