import importlib.util
import json
import re
import subprocess
import sys
import types

from pathlib import Path

import pytest

from backend.app.reporting.service.reporting_service import ReportingService


def test_rnaseq_mock_report_finds_rscript_beside_python(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock_report_root = ReportingService.build_mock_report_root()
    script = mock_report_root / 'RNAseq' / 'mock_report_generator.py'
    spec = importlib.util.spec_from_file_location('rnaseq_mock_report_generator', script)
    assert spec is not None and spec.loader is not None
    monkeypatch.setitem(sys.modules, 'numpy', types.ModuleType('numpy'))
    monkeypatch.setitem(sys.modules, 'pandas', types.ModuleType('pandas'))
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)

    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir()
    python = bin_dir / 'python'
    rscript = bin_dir / 'Rscript'
    python.touch()
    rscript.touch(mode=0o755)
    monkeypatch.setattr(generator.sys, 'executable', str(python))
    monkeypatch.setattr(generator.shutil, 'which', lambda _name: None)

    assert generator.find_rscript() == str(rscript)


def test_rnaseq_mock_report_rewrites_sample_count_and_group_table(tmp_path: Path) -> None:
    mock_report_root = ReportingService.build_mock_report_root()
    work_dir = mock_report_root / 'RNAseq'
    script = mock_report_root / 'RNAseq' / 'mock_report_generator.py'
    source_report = mock_report_root / 'RNAseq' / 'report'
    output_dir = tmp_path / 'rnaseq-report'

    subprocess.run(
        [
            sys.executable,
            str(script),
            '--project_name',
            '36例转录组',
            '--project_id',
            'REP-RNA-36',
            '--client_org',
            '吉林大学',
            '--client_name',
            'A',
            '--n_case',
            '18',
            '--n_control',
            '18',
            '--case_name',
            'A',
            '--control_name',
            'B',
            '--output_dir',
            str(output_dir),
            '--source_report',
            str(source_report),
        ],
        check=True,
        cwd=work_dir,
    )

    html = (output_dir / 'report.html').read_text(encoding='utf-8')

    summary_start = html.index('<div id="摘要"')
    summary_end = html.index('<p>\u2003\u2003（2）', summary_start)
    summary = html[summary_start:summary_end]

    assert re.search(r'完成\s*<span[^>]*><strong>36</strong></span>\s*个样本', summary)
    assert 'A_18' in summary
    assert 'B_18' in summary
    assert '0.89Gb' not in summary
    assert '>ctrl<' not in summary
    assert '>OE<' not in summary

    scripts = re.findall(r'<script type="application/json" data-for="[^"]+">(.*?)</script>', html, flags=re.S)
    payloads = [json.loads(script) for script in scripts if script.strip().startswith('{')]

    fastp_payload = next(
        payload
        for payload in payloads
        if 'Clean_Read_Length' in payload.get('x', {}).get('container', '')
    )
    assert len(fastp_payload['x']['data'][0]) == 36
    assert fastp_payload['x']['data'][0][0] == 'A_1'
    assert fastp_payload['x']['data'][0][-1] == 'B_18'
    clean_bases = [float(str(value).rstrip('G')) for value in fastp_payload['x']['data'][6]]
    assert min(clean_bases) >= 6.0
    assert sum(clean_bases) > 200
    assert f'{min(clean_bases):.2f}'.rstrip('0').rstrip('.') in summary

    alignment_payload = next(
        payload
        for payload in payloads
        if 'Total_Map' in payload.get('x', {}).get('container', '')
    )
    assert len(alignment_payload['x']['data'][0]) == 36
    assert alignment_payload['x']['data'][0][0] == 'A_1'
    assert alignment_payload['x']['data'][0][-1] == 'B_18'

    visual_start = html.index('3.3.2')
    visual_end = html.index('3.4 基因差异表达分析', visual_start)
    visual_section = html[visual_start:visual_end]
    assert 'mock_fpkm_boxplot' in visual_section
    assert 'mock_fpkm_correlation_heatmap' in visual_section
    assert 'mock_fpkm_pca' in visual_section
    assert 'ctrl_1' not in visual_section
    assert 'OE_1' not in visual_section
