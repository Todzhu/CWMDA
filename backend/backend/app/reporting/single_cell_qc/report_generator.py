import os

from collections.abc import Callable
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from backend.app.reporting.single_cell_qc.fastp_result import aggregate_fastp_results
from backend.app.reporting.single_cell_qc.figures import build_all_figures

TEMPLATE_DIR = Path(__file__).with_name('templates')


def _format_count(value: int) -> str:
    value = int(value)
    for divisor, suffix in ((1_000_000_000, 'B'), (1_000_000, 'M'), (1_000, 'k')):
        if abs(value) >= divisor:
            return f'{value / divisor:.2f}{suffix}'
    return str(value)


def _format_bases(value: int) -> str:
    return f'{int(value) / 1_000_000_000:.2f} Gb'


def _format_bytes(value: int) -> str:
    value = int(value)
    for divisor, suffix in ((1024**4, 'TiB'), (1024**3, 'GiB'), (1024**2, 'MiB'), (1024, 'KiB')):
        if abs(value) >= divisor:
            return f'{value / divisor:.2f} {suffix}'
    return f'{value} B'


def _format_percent(value: float) -> str:
    return f'{float(value) * 100:.2f}%'


def _sample_input_view(sample: dict[str, Any]) -> dict[str, Any]:
    snapshot = sample.get('fastq_snapshot') or {}
    pairs = snapshot.get('pairs') or []
    lanes = sorted({str(pair.get('lane')) for pair in pairs if pair.get('lane')})
    r1_lengths = sample.get('r1_read_lengths') or [pair.get('r1', {}).get('read_length') for pair in pairs]
    r2_lengths = sample.get('r2_read_lengths') or [pair.get('r2', {}).get('read_length') for pair in pairs]

    def lengths_text(values: list[Any]) -> str:
        clean = sorted({int(value) for value in values if isinstance(value, (int, float)) and value > 0})
        return '/'.join(f'{value} bp' for value in clean) if clean else '未记录'

    pair_count = int(sample.get('pair_count') or len(pairs) or 0)
    return {
        **sample,
        'pair_count': pair_count,
        'r1_file_count': len([pair for pair in pairs if pair.get('r1')]) or pair_count,
        'r2_file_count': len([pair for pair in pairs if pair.get('r2')]) or pair_count,
        'lane_text': '、'.join(lanes) if lanes else '未标注',
        'r1_length_text': lengths_text(r1_lengths),
        'r2_length_text': lengths_text(r2_lengths),
    }


def render_single_cell_qc_html(
    report: dict[str, Any],
    samples: list[dict[str, Any]],
    output_path: str | Path,
    *,
    rscript_bin: str | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> Path:
    if not samples:
        raise ValueError('报告没有可渲染的样本')
    samples = [_sample_input_view(sample) for sample in samples]
    aggregate = aggregate_fastp_results([sample['stats'] for sample in samples])
    figures = build_all_figures(samples, rscript_bin=rscript_bin, should_cancel=should_cancel)
    environment = Environment(
        loader=FileSystemLoader(TEMPLATE_DIR),
        autoescape=True,
        undefined=StrictUndefined,
    )
    template = environment.get_template('report.html.j2')
    report_date = report['report_date']
    if hasattr(report_date, 'isoformat'):
        report_date = report_date.isoformat()
    report_view = {**report, 'report_date': report_date}
    project_fields = [
        ('主项目号', report['main_project_no']),
        ('项目名称', report['project_name']),
        ('客户单位', report['client_org']),
        ('联系人', report['client_name']),
        ('物种', report['species']),
        ('测序平台', report['platform']),
        ('测序模式', '双端测序（PE）'),
        ('压缩 FASTQ 总大小', _format_bytes(sum(sample.get('input_size', 0) for sample in samples))),
    ]
    html = template.render(
        report=report_view,
        samples=samples,
        aggregate=aggregate,
        figures=figures,
        project_fields=project_fields,
        profile_sections=(
            ('逐碱基平均质量', 'quality_r1', 'quality_r2', '06 / Per-base Quality'),
            ('逐碱基碱基组成', 'content_r1', 'content_r2', '07 / Base Composition'),
        ),
        format_count=_format_count,
        format_bases=_format_bases,
        format_bytes=_format_bytes,
        format_percent=_format_percent,
    )
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f'.{destination.name}.tmp')
    temporary.write_text(html, encoding='utf-8')
    os.replace(temporary, destination)
    return destination
