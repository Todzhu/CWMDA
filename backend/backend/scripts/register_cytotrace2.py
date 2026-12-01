"""Register CytoTRACE2 as an analysis tool.

Run from the backend repo root:
    python backend/scripts/register_cytotrace2.py
"""

from __future__ import annotations

import json

from backend.core.path_conf import TOOLS_DIR
from backend.scripts._tool_registrar import (
    build_database_url,
    coerce_default,
    normalize_param_item,
    upsert_cloud_tool,
)


TOOL_ROOT = TOOLS_DIR / 'scRNA' / 'cytotrace2'
CONFIG_PATH = TOOL_ROOT / 'docs' / 'cytotrace2_tool_config.json'
TOOL_TITLE = 'CytoTRACE2 细胞分化潜能预测'
SCRIPT_PATH = 'scRNA/cytotrace2/scripts/cytotrace2.R'
PREVIEW_URL = '/api/v1/sys/analysis-tools/tools/data/scRNA/cytotrace2/docs/preview.png'
EXAMPLE_URL = '/api/v1/sys/analysis-tools/tools/data/scRNA/cytotrace2/data/Pancreas_10x_downsampled.rds'


def append_missing_runtime_params(param_properties: dict, param_order: list[str]) -> None:
    extras = {
        'slot_type': {
            'type': 'string',
            'widget': 'select',
            'title': '表达矩阵 Slot',
            'description': 'Seurat 对象中用于分析的表达矩阵 slot',
            'default': 'counts',
            'enum': ['counts', 'data'],
            'required': False,
            'group': '核心参数',
        },
        'batch_size': {
            'type': 'integer',
            'widget': 'int',
            'title': '批量处理大小',
            'description': '大数据集分批处理的细胞数量',
            'default': 10000,
            'required': False,
            'minimum': 1000,
            'maximum': 100000,
            'step': 1000,
            'group': '性能参数',
        },
        'ncores': {
            'type': 'integer',
            'widget': 'int',
            'title': '并行核心数',
            'description': '用于加速计算的 CPU 核心数',
            'default': 4,
            'required': False,
            'minimum': 1,
            'maximum': 32,
            'step': 1,
            'group': '性能参数',
        },
    }

    insert_after = 'celltype_col'
    insert_at = param_order.index(insert_after) + 1 if insert_after in param_order else len(param_order)
    for key, value in reversed(list(extras.items())):
        if key in param_properties:
            continue
        param_properties[key] = value
        param_order.insert(insert_at, key)


def load_tool_payload() -> dict:
    config = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
    basic = config['basic_info']

    input_files = []
    for file_item in config.get('input_files', []):
        item = dict(file_item)
        if item.get('key') == 'input' and not item.get('extensions'):
            item['extensions'] = '.rds,.rda,.rdata'
        input_files.append(item)

    param_properties = {}
    param_order = []
    for raw_item in config.get('param_items', []):
        key, item = normalize_param_item(raw_item)
        param_properties[key] = item
        param_order.append(key)
    append_missing_runtime_params(param_properties, param_order)

    example_data = []
    for raw_item in config.get('example_items', []):
        item = dict(raw_item)
        if item.get('key') == 'input':
            item['url'] = EXAMPLE_URL
        example_data.append(item)

    return {
        'title': config.get('tool_title') or TOOL_TITLE,
        'omics_category': 'scRNA',
        'description': 'CytoTRACE2 单细胞分化潜能预测工具，基于单细胞表达矩阵预测每个细胞的潜能评分和分化状态并输出可视化结果。',
        'icon': PREVIEW_URL,
        'color': '#722ed1',
        'func_category': '发育轨迹分析',
        'status': 1,
        'sort': 0,
        'runner_type': basic.get('runner_type') or 'r_script',
        'script_path': SCRIPT_PATH,
        'env_type': basic.get('env_type') or 'system',
        'env_config': json.dumps(basic.get('env_config') or {}, ensure_ascii=False),
        'is_long_running': bool(basic.get('is_long_running', True)),
        'estimated_duration': 900,
        'input_schema': json.dumps({'files': input_files}, ensure_ascii=False),
        'param_schema': json.dumps(
            {'type': 'object', 'properties': param_properties, 'order': param_order},
            ensure_ascii=False,
        ),
        'output_config': json.dumps({'outputs': config.get('output_items', [])}, ensure_ascii=False),
        'example_data': json.dumps(example_data, ensure_ascii=False),
        'guide_doc': basic.get('guide_doc') or '',
        'video_url': basic.get('video_url') or '',
    }


def main() -> None:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f'Tool config not found: {CONFIG_PATH}')

    script_file = TOOLS_DIR / SCRIPT_PATH
    if not script_file.exists():
        raise FileNotFoundError(f'Tool script not found: {script_file}')

    preview_file = TOOL_ROOT / 'docs' / 'preview.png'
    if not preview_file.exists():
        raise FileNotFoundError(f'Tool preview not found: {preview_file}')

    upsert_cloud_tool(load_tool_payload(), script_path=SCRIPT_PATH)


if __name__ == '__main__':
    main()
