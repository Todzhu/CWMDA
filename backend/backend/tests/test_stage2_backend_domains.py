from __future__ import annotations

import asyncio
import importlib
import importlib.util
import os
import subprocess
import time
import zipfile
from collections import defaultdict
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import ValidationError
from starlette.requests import Request
from starlette.responses import Response


# ---------------------------------------------------------------------------
# 1. projectInfo / LIMS
# ---------------------------------------------------------------------------


def test_lims_sync_to_cache_aborts_when_remote_empty_and_cache_nonempty(monkeypatch):
    from backend.app.projectInfo.service.lims_project_service import LimsProjectService, LimsProjectServiceError

    service = LimsProjectService()
    monkeypatch.setattr(service, 'ensure_cache_tables', AsyncMock())
    monkeypatch.setattr(service, '_create_sync_log', AsyncMock(return_value=11))
    finish_mock = AsyncMock()
    monkeypatch.setattr(service, '_finish_sync_log', finish_mock)
    monkeypatch.setattr(service, '_fetch_remote_projects', lambda: [])

    executed_sql: list[str] = []

    async def fake_execute(stmt, params=None):
        sql = str(stmt)
        executed_sql.append(sql)
        res = MagicMock()
        res.scalar.return_value = 42
        return res

    db = MagicMock()
    db.execute = AsyncMock(side_effect=fake_execute)
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    with pytest.raises(LimsProjectServiceError, match='中止覆盖本地 42 条缓存数据'):
        asyncio.run(service.sync_to_cache(db))

    assert not any('DELETE FROM' in sql for sql in executed_sql)
    db.rollback.assert_awaited_once()
    finish_mock.assert_awaited_once()
    assert finish_mock.await_args.kwargs['status'] == 'error'


def test_lims_sync_to_cache_chunks_large_inserts(monkeypatch):
    from backend.app.projectInfo.service.lims_project_service import LimsProjectService, PROJECT_INFO_COLUMNS

    service = LimsProjectService()
    monkeypatch.setattr(service, 'ensure_cache_tables', AsyncMock())
    monkeypatch.setattr(service, '_create_sync_log', AsyncMock(return_value=12))
    monkeypatch.setattr(service, '_finish_sync_log', AsyncMock())

    rows = [{col: (i if col == 'id' else f'v{i}') for col in PROJECT_INFO_COLUMNS} for i in range(5)]
    monkeypatch.setattr(service, '_fetch_remote_projects', lambda: rows)

    insert_batch_sizes: list[int] = []

    async def fake_execute(stmt, params=None):
        if 'INSERT INTO' in str(stmt):
            insert_batch_sizes.append(len(params))
        return MagicMock()

    db = MagicMock()
    db.execute = AsyncMock(side_effect=fake_execute)
    db.commit = AsyncMock()
    db.rollback = AsyncMock()

    result = asyncio.run(service.sync_to_cache(db, batch_size=2))
    assert result == {'total': 5, 'synced': 5, 'status': 'success'}
    assert insert_batch_sizes == [2, 2, 1]


def test_lims_resolve_cached_project_escapes_like_wildcards(monkeypatch):
    from backend.app.projectInfo.service.lims_project_service import LimsProjectService

    service = LimsProjectService()
    monkeypatch.setattr(service, '_ensure_cache_tables_once', AsyncMock())

    queries: list[tuple[str, dict]] = []

    async def fake_execute(stmt, params=None):
        sql = str(stmt)
        queries.append((sql, dict(params or {})))
        res = MagicMock()
        if 'LIKE :project_no_prefix' in sql:
            res.mappings.return_value.all.return_value = [
                {'project_no': 'P_100-1', 'project_name': 'Good Project', 'customer_company': 'OrgA', 'project_contact_name': 'Alice'},
                {'project_no': 'PX100-1', 'project_name': 'Wildcard Leakage', 'customer_company': 'OrgB', 'project_contact_name': 'Bob'},
            ]
        else:
            res.mappings.return_value.all.return_value = []
        return res

    db = MagicMock()
    db.execute = AsyncMock(side_effect=fake_execute)

    resolved = asyncio.run(service.resolve_cached_project(db, 'P_100'))
    like_queries = [(sql, params) for sql, params in queries if 'LIKE :project_no_prefix' in sql]
    assert len(like_queries) == 1
    like_sql, like_params = like_queries[0]
    assert 'ESCAPE' in like_sql
    assert like_params['project_no_prefix'] == 'P\\_100-%'
    assert resolved['match_type'] == 'prefix'
    assert len(resolved['items']) == 1
    assert resolved['items'][0]['project_no'] == 'P_100-1'


def test_lims_beat_task_skips_when_sync_redis_lock_busy(monkeypatch):
    from backend.app.task.tasks.project_info import tasks as lims_tasks

    @contextmanager
    def busy_lock(*_args, **_kwargs):
        yield False

    sync_mock = MagicMock()
    monkeypatch.setattr(lims_tasks, 'sync_redis_lock', busy_lock)
    monkeypatch.setattr(lims_tasks.LimsProjectService, 'sync_to_cache_sync', sync_mock)

    result = lims_tasks.sync_project_info_cache()
    assert result['status'] == 'skipped'
    sync_mock.assert_not_called()


# ---------------------------------------------------------------------------
# 2. singlecellLab
# ---------------------------------------------------------------------------


def test_singlecell_lab_honors_x_forwarded_proto_for_origin_and_cookie(monkeypatch):
    from backend.app.singlecellLab import service as lab_service

    monkeypatch.setattr(lab_service.settings, 'COOKIE_SECURE', False)
    monkeypatch.setattr(lab_service.settings, 'COOKIE_SAMESITE', 'lax')
    monkeypatch.setattr(
        lab_service,
        'jwt_decode',
        lambda _token: SimpleNamespace(expire_time=datetime.now().astimezone() + timedelta(hours=1)),
    )

    scope = {
        'type': 'http',
        'method': 'POST',
        'scheme': 'http',
        'path': '/singlecell-lab/api/run',
        'headers': [
            (b'host', b'lab.internal'),
            (b'x-forwarded-proto', b'https'),
            (b'origin', b'https://lab.internal'),
        ],
        'query_string': b'',
        'server': ('lab.internal', 80),
    }
    request = Request(scope)

    # Should accept https origin when x-forwarded-proto=https
    lab_service.verify_write_origin(request)

    response = Response()
    lab_service.set_session_cookie(request, response, 'fake.jwt.token')
    set_cookie = response.headers.get('set-cookie', '')
    assert 'Secure' in set_cookie


def test_singlecell_lab_proxy_token_cache_invalidates_on_change_and_unlink(tmp_path, monkeypatch):
    from backend.app.singlecellLab import service as lab_service
    from backend.common.exception import errors

    token_file = tmp_path / 'proxy.token'
    token_file.write_text('token-v1\n', encoding='utf-8')
    monkeypatch.setattr(lab_service.settings, 'SINGLECELL_LAB_PROXY_TOKEN_FILE', str(token_file))
    monkeypatch.setattr(lab_service, '_PROXY_TOKEN_CACHE', None)

    assert asyncio.run(lab_service.read_proxy_token()) == 'token-v1'
    assert asyncio.run(lab_service.read_proxy_token()) == 'token-v1'

    token_file.write_text('token-v2-updated\n', encoding='utf-8')
    assert asyncio.run(lab_service.read_proxy_token()) == 'token-v2-updated'

    token_file.unlink()
    with pytest.raises(errors.HTTPError) as exc_info:
        asyncio.run(lab_service.read_proxy_token())
    assert exc_info.value.status_code == 503


# ---------------------------------------------------------------------------
# 3. reporting & single_cell_qc
# ---------------------------------------------------------------------------


def test_reporting_cleanup_preserves_report_version_and_inflight_pdf_tmp(tmp_path):
    from backend.app.task.tasks.reporting import cleanup_report_output_dir

    (tmp_path / 'report.html').write_text('<html></html>', encoding='utf-8')
    (tmp_path / 'report.pdf').write_bytes(b'%PDF-1.4')
    (tmp_path / 'report.version').write_text('v20', encoding='utf-8')
    (tmp_path / '.report.pdf.12345.abcd1234.tmp').write_bytes(b'in-flight')
    (tmp_path / 'scratch.txt').write_text('remove-me', encoding='utf-8')

    cleanup_report_output_dir(tmp_path, keep_filenames={'report.pdf', 'report.version'})

    assert (tmp_path / 'report.html').exists()
    assert (tmp_path / 'report.pdf').exists()
    assert (tmp_path / 'report.version').exists()
    assert (tmp_path / '.report.pdf.12345.abcd1234.tmp').exists()
    assert not (tmp_path / 'scratch.txt').exists()


def test_report_job_create_rejects_unsafe_display_text():
    from backend.app.reporting.schema.reporting import ReportJobCreate

    valid_payload = {
        'project_type': 'proteomics',
        'project_name': '人类肝脏蛋白组学分析（2026）',
        'project_id': 'PRJ-2026-001',
        'client_org': '某某医院',
        'client_name': '张三',
        'case_name': 'Case',
        'control_name': 'Ctrl',
        'n_case': 3,
        'n_control': 3,
    }
    assert ReportJobCreate(**valid_payload).project_name == valid_payload['project_name']

    for field in ('project_name', 'client_org', 'client_name'):
        with pytest.raises(ValidationError):
            ReportJobCreate(**{**valid_payload, field: '--evil-flag'})
        with pytest.raises(ValidationError):
            ReportJobCreate(**{**valid_payload, field: '<script>alert(1)</script>'})


def test_single_cell_qc_report_template_handles_zero_raw_reads_and_bases(tmp_path, monkeypatch):
    from backend.app.reporting.single_cell_qc import report_generator as rg
    from backend.app.reporting.single_cell_qc.fastp_result import load_fastp_result
    from backend.common.storage import get_report_templates_root

    fixture = get_report_templates_root() / 'RNAseq' / 'report' / '01.data_clean' / 'fastp' / 'OE_1_fastp.json'
    if not fixture.is_file():
        pytest.skip(f'External fastp fixture not present at {fixture}')
    stats = load_fastp_result(fixture)
    stats['raw']['reads'] = 0
    stats['raw']['bases'] = 0
    stats['clean']['reads'] = 0
    stats['clean']['bases'] = 0

    monkeypatch.setattr(rg, 'build_all_figures', lambda *_a, **_kw: defaultdict(lambda: '<svg></svg>'))

    report = {
        'report_no': 'BZ202611270001',
        'report_title': '空样本单细胞质控报告',
        'report_date': date(2026, 11, 27),
        'main_project_no': 'SC2611270001',
        'project_name': '空样本边界测试',
        'client_org': '测试单位',
        'client_name': '测试员',
        'species': '人',
        'platform': '10x Genomics',
        'fastp_version': 'fastp 0.24.0',
        'template_version': '20260813-4-detailed',
        'snapshot_at': '2026-11-27T12:00:00',
    }
    output = rg.render_single_cell_qc_html(
        report,
        [{'sample_id': 'EmptySample', 'input_size': 0, 'stats': stats}],
        tmp_path / 'report.html',
    )
    rendered = output.read_text(encoding='utf-8')
    assert 'EmptySample' in rendered
    assert '0.00%' in rendered


def test_fastp_runner_caches_version_lookup(monkeypatch):
    from backend.app.reporting.single_cell_qc import fastp_runner as fr_mod

    calls = 0

    def fake_run(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        return subprocess.CompletedProcess(args=['fastp', '--version'], returncode=0, stdout='', stderr='fastp 0.23.4\n')

    monkeypatch.setattr(fr_mod, 'run_cancellable_process', fake_run)
    runner = fr_mod.FastpRunner(executable='fastp')
    assert runner.version() == 'fastp 0.23.4'
    assert runner.version() == 'fastp 0.23.4'
    assert calls == 1


def test_mock_report_generators_escape_html_labels(tmp_path):
    from backend.common.storage import get_report_templates_root

    base_dir = get_report_templates_root()
    if not (base_dir / 'PTM' / 'mock_report_generator.py').is_file():
        pytest.skip(f'External mock_report templates not present at {base_dir}')

    def _load(rel_path: str, name: str):
        spec = importlib.util.spec_from_file_location(name, base_dir / rel_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    ptm_mod = _load('PTM/mock_report_generator.py', 'ptm_mock_gen_test')
    rnaseq_mod = _load('RNAseq/mock_report_generator.py', 'rnaseq_mock_gen_test')

    ptm_dir = tmp_path / 'ptm'
    ptm_dir.mkdir()
    (ptm_dir / 'report.html').write_text('<p>test_BCP-vs-control_BCP</p>', encoding='utf-8')
    (ptm_dir / 'summary.txt').write_text('test_BCP-vs-control_BCP', encoding='utf-8')
    ptm_mod.copy_and_relabel_analysis_files(ptm_dir, ['test_BCP-vs-control_BCP'], 'A<img src=x>-vs-B')
    assert '&lt;img src=x&gt;' in (ptm_dir / 'report.html').read_text(encoding='utf-8')
    assert '<img' not in (ptm_dir / 'report.html').read_text(encoding='utf-8')
    assert 'A<img src=x>-vs-B' in (ptm_dir / 'summary.txt').read_text(encoding='utf-8')

    rna_dir = tmp_path / 'rna'
    rna_dir.mkdir()
    (rna_dir / 'report.html').write_text('<p>OE-vs-ctrl</p>', encoding='utf-8')
    (rna_dir / 'summary.txt').write_text('OE-vs-ctrl', encoding='utf-8')
    rnaseq_mod.copy_and_relabel_files(rna_dir, ['OE-vs-ctrl'], 'X<b>1</b>-vs-Y')
    assert '&lt;b&gt;' in (rna_dir / 'report.html').read_text(encoding='utf-8')
    assert '<b>' not in (rna_dir / 'report.html').read_text(encoding='utf-8')
    assert 'X<b>1</b>-vs-Y' in (rna_dir / 'summary.txt').read_text(encoding='utf-8')


# ---------------------------------------------------------------------------
# 4. cloudTools & myData
# ---------------------------------------------------------------------------


def test_user_file_rename_and_move_rollback_disk_on_db_failure(tmp_path, monkeypatch):
    ufs_module = importlib.import_module('backend.app.cloudTools.service.user_file_service')

    service = ufs_module.UserFileService()
    monkeypatch.setattr(ufs_module, 'MEDIAN_DIR', tmp_path)

    user_root = tmp_path / '9' / 'cloud'
    user_root.mkdir(parents=True)
    orig_file = user_root / 'alpha.csv'
    orig_file.write_text('a,b\n1,2\n', encoding='utf-8')
    target_dir = user_root / 'sub'
    target_dir.mkdir()

    fake_file = SimpleNamespace(id=101, user_id=9, parent_id=None, name='alpha.csv', type='file', storage_path='cloud/alpha.csv')
    fake_folder = SimpleNamespace(id=202, user_id=9, parent_id=None, name='sub', type='folder', storage_path='cloud/sub')

    async def fake_get_by_id(_db, fid):
        return {101: fake_file, 202: fake_folder}.get(fid)

    monkeypatch.setattr(ufs_module.user_file_dao, 'get_by_id', AsyncMock(side_effect=fake_get_by_id))
    monkeypatch.setattr(ufs_module.user_file_dao, 'check_name_exists', AsyncMock(return_value=False))
    monkeypatch.setattr(ufs_module.user_file_dao, 'update', AsyncMock(side_effect=RuntimeError('db failed')))

    db = MagicMock()
    db.flush = AsyncMock()
    db.refresh = AsyncMock()

    # rename failure rolls back disk path
    with pytest.raises(RuntimeError, match='db failed'):
        asyncio.run(service.rename(db, user_id=9, file_id=101, new_name='beta.csv'))
    assert orig_file.exists()
    assert not (user_root / 'beta.csv').exists()

    # move failure rolls back disk path
    with pytest.raises(RuntimeError, match='db failed'):
        asyncio.run(service.move(db, user_id=9, file_id=101, target_parent_id=202))
    assert orig_file.exists()
    assert not (target_dir / 'alpha.csv').exists()


def test_user_message_clear_all_uses_single_bulk_delete():
    from backend.app.cloudTools.crud.crud_user_message import user_message_dao

    db = MagicMock()
    res = MagicMock()
    res.rowcount = 5
    db.execute = AsyncMock(return_value=res)
    db.delete = AsyncMock()

    deleted = asyncio.run(user_message_dao.clear_all(db, user_id=7))
    assert deleted == 5
    db.execute.assert_awaited_once()
    stmt_sql = str(db.execute.await_args.args[0])
    assert 'DELETE FROM' in stmt_sql.upper()
    db.delete.assert_not_called()


def test_task_download_all_zips_outputs_and_excludes_internal_files(tmp_path):
    from backend.app.cloudTools.api.v1.execute import _ensure_task_results_zip, _scan_task_files

    (tmp_path / 'plot.png').write_bytes(b'\x89PNG')
    (tmp_path / 'sub').mkdir()
    (tmp_path / 'sub' / 'table.csv').write_text('x,y\n1,2\n', encoding='utf-8')
    (tmp_path / 'run.log').write_text('log', encoding='utf-8')
    (tmp_path / 'run_manifest.json').write_text('{}', encoding='utf-8')
    (tmp_path / '.execution.lock').write_text('', encoding='utf-8')
    (tmp_path / '.hidden.tmp').write_text('tmp', encoding='utf-8')

    zip_path = _ensure_task_results_zip(tmp_path, task_id=88)
    assert zip_path.is_file()
    with zipfile.ZipFile(zip_path, 'r') as zf:
        assert set(zf.namelist()) == {'plot.png', 'sub/table.csv'}

    # Re-scanning must not include the generated .downloads archive
    scanned_names = {item['name'] for item in _scan_task_files(tmp_path)}
    assert scanned_names == {'plot.png', 'sub/table.csv'}


# ---------------------------------------------------------------------------
# 5. scPipeline
# ---------------------------------------------------------------------------


def test_expired_run_versions_preserves_protected_and_recent(tmp_path):
    from backend.app.scPipeline.service.download_cache import expired_run_versions

    runs = tmp_path / '.runs'
    runs.mkdir()
    now = time.time()
    specs = [
        ('v_oldest', now - 500),
        ('v_old', now - 400),
        ('v_step', now - 300),
        ('v_recent1', now - 200),
        ('v_recent2', now - 100),
        ('v_active', now - 50),
    ]
    for name, mtime in specs:
        d = runs / name
        d.mkdir()
        (d / 'dummy.txt').write_text('data', encoding='utf-8')
        os.utime(d, (mtime, mtime))

    expired = expired_run_versions(
        tmp_path,
        protected_versions={'v_active', 'v_step'},
        keep_recent=2,
    )
    assert {p.name for p in expired} == {'v_oldest', 'v_old'}


def test_sc_pipeline_step_schemas_endpoint_exposes_bounds_and_models():
    from backend.app.scPipeline.api.v1.sc_pipeline import get_step_schemas

    resp = asyncio.run(get_step_schemas())
    data = resp.data
    assert set(data['steps'].keys()) == {
        'data_load',
        'cell_filter',
        'cluster',
        'marker_gene',
        'cell_annotation',
        'report',
    }
    doublet_prop = data['steps']['cell_filter']['properties']['doublet_rate']
    assert doublet_prop['exclusiveMinimum'] == 0
    assert doublet_prop['exclusiveMaximum'] == 100
    assert 'cell_filter' in data['aliases']
    model_ids = {m['id'] for m in data['celltypist_models']}
    assert 'Immune_All_High.pkl' in model_ids
    assert 'Adult_Mouse_Gut.pkl' in model_ids


def test_sc_pipeline_cancel_auxiliary_plot_restores_completed_annotation(monkeypatch):
    from backend.app.scPipeline.api.v1 import sc_pipeline as sc_api

    prev_completed_at = datetime(2026, 11, 20, 10, 0, 0)
    step = SimpleNamespace(
        id=50,
        step_index=4,
        step_type='cell_annotation',
        status='queued',
        task_id='task-aux-1',
        params={'annotation_action': 'plot_marker_expression', 'gene_expression_genes': ['CD3D']},
        error_message=None,
        completed_at=None,
        result_data={'annotation_completed': True},
        execution_context={
            'auxiliary': True,
            'previous_status': 'completed',
            'previous_params': {'annotation_action': 'auto_annotation', 'database': 'PanglaoDB'},
            'previous_error_message': None,
            'previous_completed_at': prev_completed_at.isoformat(),
        },
    )
    pipeline = SimpleNamespace(id=9, user_id=1, status='running', current_step=4, updated_at=None, steps=[step])

    monkeypatch.setattr(sc_api.sc_pipeline_crud, 'get_by_id', AsyncMock(return_value=pipeline))
    monkeypatch.setattr(sc_api.sc_pipeline_crud, 'get_step', AsyncMock(return_value=step))
    monkeypatch.setattr(sc_api.run_sc_pipeline_step.app.control, 'revoke', MagicMock())

    db = MagicMock()
    db.commit = AsyncMock()
    req = SimpleNamespace(user=SimpleNamespace(id=1))

    resp = asyncio.run(sc_api.cancel_pipeline_step(req, db, pipeline_id=9, step_index=4))
    assert resp.code == 200
    assert step.status == 'completed'
    assert step.params == {'annotation_action': 'auto_annotation', 'database': 'PanglaoDB'}
    assert step.completed_at == prev_completed_at
    assert step.execution_context is None
    assert pipeline.status == 'completed'


def test_sc_pipeline_prepare_zip_does_not_lock_db_row_for_update(tmp_path, monkeypatch):
    from backend.app.scPipeline.api.v1 import sc_pipeline as sc_api

    out_root = tmp_path / 'out'
    out_root.mkdir()
    (out_root / 'result.rds').write_bytes(b'rds')

    step = SimpleNamespace(step_index=0, step_type='data_load', status='completed', task_id='t1')
    pipeline = SimpleNamespace(
        id=15,
        user_id=2,
        status='completed',
        updated_at=datetime(2026, 11, 27, 12, 0, 0),
        metadata_json={'project_id': 'P15'},
        steps=[step],
    )

    get_by_id_mock = AsyncMock(return_value=pipeline)
    monkeypatch.setattr(sc_api.sc_pipeline_crud, 'get_by_id', get_by_id_mock)
    monkeypatch.setattr(sc_api, 'ScanpyPipelineRunner', lambda *_a, **_kw: SimpleNamespace(output_root=out_root))

    db = MagicMock()
    res_pipeline, zip_path = asyncio.run(sc_api._prepare_pipeline_results_zip(db, pipeline_id=15, user_id=2))
    assert res_pipeline is pipeline
    assert zip_path.is_file()
    assert get_by_id_mock.await_args.kwargs.get('for_update', False) is False


def test_sc_pipeline_recovery_notifies_user_on_lost_step_failure(tmp_path, monkeypatch):
    from backend.app.task.tasks import sc_pipeline_recovery as recovery

    pipeline = SimpleNamespace(id=21, user_id=3, name='Liver_SC', metadata_json={})
    step = SimpleNamespace(
        id=210,
        step_index=2,
        step_type='cluster',
        status='running',
        task_id='lost-task-1',
        worker_hostname='worker@1',
        started_at=datetime.now() - timedelta(hours=1),
        published_at=None,
        params={},
    )

    monkeypatch.setattr(recovery, 'pipeline_output_root', lambda _p, _u: tmp_path)
    monkeypatch.setattr(recovery, 'task_is_lost', lambda *_a, **_kw: True)
    monkeypatch.setattr(recovery, 'fail_step', lambda *_a, **_kw: {'status': 'error', 'step_id': 210})
    notify_mock = MagicMock()
    monkeypatch.setattr(recovery, '_notify_pipeline_step', notify_mock)

    db = MagicMock()
    outcome = recovery.recover_step(db, pipeline, step)
    assert outcome == 'failed'
    notify_mock.assert_called_once_with(
        db,
        user_id=3,
        pipeline_id=21,
        pipeline_name='Liver_SC',
        step_index=2,
        step_type='cluster',
        status='error',
    )
