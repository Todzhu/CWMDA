import json
from pathlib import Path
from typing import Any


class FastpResultError(ValueError):
    """Raised when a fastp result does not match the supported schema."""


def _mapping(payload: dict, key: str) -> dict:
    value = payload.get(key)
    if not isinstance(value, dict):
        raise FastpResultError(f'fastp 结果缺少 {key}')
    return value


def _number(payload: dict, key: str) -> int | float:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FastpResultError(f'fastp 结果字段 {key} 类型无效')
    return value


def _optional_number(payload: dict, key: str, default: int | float = 0) -> int | float:
    value = payload.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FastpResultError(f'fastp 结果字段 {key} 类型无效')
    return value


def _curve(payload: dict, section: str, curve_name: str) -> list[float]:
    curves = _mapping(_mapping(payload, section), curve_name)
    values = curves.get('mean') if curve_name == 'quality_curves' else None
    if not isinstance(values, list) or not all(isinstance(item, (int, float)) for item in values):
        raise FastpResultError(f'fastp 结果缺少 {section}.{curve_name}.mean')
    return [float(item) for item in values]


def normalize_fastp_payload(payload: dict[str, Any]) -> dict[str, Any]:
    summary = _mapping(payload, 'summary')
    before = _mapping(summary, 'before_filtering')
    after = _mapping(summary, 'after_filtering')
    filtering = _mapping(payload, 'filtering_result')
    adapter = _mapping(payload, 'adapter_cutting')

    def metrics(section: dict) -> dict:
        bases = int(_number(section, 'total_bases'))
        q20_bases = int(_number(section, 'q20_bases'))
        q30_bases = int(_number(section, 'q30_bases'))
        return {
            'reads': int(_number(section, 'total_reads')),
            'bases': bases,
            'q20_bases': q20_bases,
            'q30_bases': q30_bases,
            'q20_rate': q20_bases / bases if bases else 0.0,
            'q30_rate': q30_bases / bases if bases else 0.0,
            'gc_rate': float(_number(section, 'gc_content')),
            'read1_mean_length': float(_optional_number(section, 'read1_mean_length')),
            'read2_mean_length': float(_optional_number(section, 'read2_mean_length')),
        }

    reads: dict[str, dict[str, dict[str, list[float]]]] = {}
    for read_name in ('read1', 'read2'):
        reads[read_name] = {}
        for phase_name, phase_key in (('raw', 'before_filtering'), ('clean', 'after_filtering')):
            section = f'{read_name}_{phase_key}'
            content = _mapping(_mapping(payload, section), 'content_curves')
            base_content: dict[str, list[float]] = {}
            for base in ('A', 'T', 'C', 'G', 'N'):
                values = content.get(base)
                if not isinstance(values, list) or not all(isinstance(item, (int, float)) for item in values):
                    raise FastpResultError(f'fastp 结果缺少 {section}.content_curves.{base}')
                base_content[base] = [float(item) for item in values]
            reads[read_name][phase_name] = {
                'quality': _curve(payload, section, 'quality_curves'),
                'base_content': base_content,
            }

    raw = metrics(before)
    clean = metrics(after)
    duplication = payload.get('duplication') or {}
    if not isinstance(duplication, dict):
        raise FastpResultError('fastp 结果字段 duplication 类型无效')
    insert_size = payload.get('insert_size') or {}
    if not isinstance(insert_size, dict):
        raise FastpResultError('fastp 结果字段 insert_size 类型无效')
    raw_reads = raw['reads']
    raw_bases = raw['bases']
    trimmed_reads = int(_number(adapter, 'adapter_trimmed_reads'))
    trimmed_bases = int(_number(adapter, 'adapter_trimmed_bases'))
    corrected_reads = int(_optional_number(filtering, 'corrected_reads'))
    corrected_bases = int(_optional_number(filtering, 'corrected_bases'))
    return {
        'raw': raw,
        'clean': clean,
        'clean_rate': clean['reads'] / raw['reads'] if raw['reads'] else 0.0,
        'filtering': {
            'passed_reads': int(_number(filtering, 'passed_filter_reads')),
            'low_quality_reads': int(_number(filtering, 'low_quality_reads')),
            'too_many_n_reads': int(_number(filtering, 'too_many_N_reads')),
            'too_short_reads': int(_number(filtering, 'too_short_reads')),
            'too_long_reads': int(_optional_number(filtering, 'too_long_reads')),
        },
        'adapter': {
            'trimmed_reads': trimmed_reads,
            'trimmed_bases': trimmed_bases,
            'trimmed_read_rate': trimmed_reads / raw_reads if raw_reads else 0.0,
            'trimmed_base_rate': trimmed_bases / raw_bases if raw_bases else 0.0,
        },
        'correction': {
            'corrected_reads': corrected_reads,
            'corrected_bases': corrected_bases,
            'corrected_read_rate': corrected_reads / raw_reads if raw_reads else 0.0,
            'corrected_base_rate': corrected_bases / raw_bases if raw_bases else 0.0,
        },
        'duplication_rate': float(_optional_number(duplication, 'rate')),
        'insert_size_peak': int(_optional_number(insert_size, 'peak')),
        'reads': reads,
    }


def load_fastp_result(path: str | Path) -> dict[str, Any]:
    try:
        payload = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise FastpResultError('fastp JSON 无法读取') from exc
    if not isinstance(payload, dict):
        raise FastpResultError('fastp JSON 顶层结构无效')
    return normalize_fastp_payload(payload)


def aggregate_fastp_results(sample_results: list[dict[str, Any]]) -> dict[str, Any]:
    if not sample_results:
        raise FastpResultError('没有可汇总的样本结果')
    aggregate: dict[str, Any] = {'sample_count': len(sample_results)}
    for phase in ('raw', 'clean'):
        totals = {
            key: sum(int(item[phase][key]) for item in sample_results)
            for key in ('reads', 'bases', 'q20_bases', 'q30_bases')
        }
        bases = totals['bases']
        gc_bases = sum(float(item[phase]['gc_rate']) * int(item[phase]['bases']) for item in sample_results)
        aggregate[phase] = {
            **totals,
            'q20_rate': totals['q20_bases'] / bases if bases else 0.0,
            'q30_rate': totals['q30_bases'] / bases if bases else 0.0,
            'gc_rate': gc_bases / bases if bases else 0.0,
        }
    aggregate['clean_rate'] = (
        aggregate['clean']['reads'] / aggregate['raw']['reads'] if aggregate['raw']['reads'] else 0.0
    )
    aggregate['filtering'] = {
        key: sum(int(item['filtering'][key]) for item in sample_results)
        for key in ('passed_reads', 'low_quality_reads', 'too_many_n_reads', 'too_short_reads', 'too_long_reads')
    }
    raw_reads = aggregate['raw']['reads']
    raw_bases = aggregate['raw']['bases']
    adapter_reads = sum(int(item['adapter']['trimmed_reads']) for item in sample_results)
    adapter_bases = sum(int(item['adapter']['trimmed_bases']) for item in sample_results)
    aggregate['adapter'] = {
        'trimmed_reads': adapter_reads,
        'trimmed_bases': adapter_bases,
        'trimmed_read_rate': adapter_reads / raw_reads if raw_reads else 0.0,
        'trimmed_base_rate': adapter_bases / raw_bases if raw_bases else 0.0,
    }
    corrected_reads = sum(int(item['correction']['corrected_reads']) for item in sample_results)
    corrected_bases = sum(int(item['correction']['corrected_bases']) for item in sample_results)
    aggregate['correction'] = {
        'corrected_reads': corrected_reads,
        'corrected_bases': corrected_bases,
        'corrected_read_rate': corrected_reads / raw_reads if raw_reads else 0.0,
        'corrected_base_rate': corrected_bases / raw_bases if raw_bases else 0.0,
    }
    aggregate['duplication_rate'] = (
        sum(float(item['duplication_rate']) * int(item['raw']['reads']) for item in sample_results) / raw_reads
        if raw_reads
        else 0.0
    )
    return aggregate
