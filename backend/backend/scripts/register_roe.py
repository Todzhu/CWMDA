"""Register ROE as an analysis tool.

Run from the backend repo root:
    python backend/scripts/register_roe.py
"""

from __future__ import annotations

import json

from backend.core.path_conf import TOOLS_DIR
from backend.scripts._tool_registrar import (
    build_database_url,
    coerce_default,
    normalize_param_item as _normalize_param_item,
    upsert_cloud_tool,
)


TOOL_ROOT = TOOLS_DIR / 'scRNA' / 'roe'
CONFIG_PATH = TOOL_ROOT / 'docs' / 'roe_tool_config.json'
README_PATH = TOOL_ROOT / 'docs' / 'README.md'
TOOL_TITLE = 'ROE 分析'
SCRIPT_PATH = 'scRNA/roe/scripts/roe.R'
PREVIEW_URL = '/api/v1/sys/analysis-tools/tools/data/scRNA/roe/docs/ROE.png'
EXAMPLE_URL = '/api/v1/sys/analysis-tools/tools/data/scRNA/roe/data/all_cell_features.xls'


def normalize_param_item(raw_item: dict) -> tuple[str, dict]:
    return _normalize_param_item(
        raw_item,
        default_file_key_by_widget={'column_select': 'data_input'},
    )


def load_guide_doc(config: dict) -> str:
    if README_PATH.exists():
        readme = README_PATH.read_text(encoding='utf-8').strip()
        if readme and readme != '# Tool README':
            return readme
    return config.get('basic_info', {}).get('guide_doc') or ''


def load_tool_payload() -> dict:
    config = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
    basic = config['basic_info']

    input_files = []
    for file_item in config.get('input_files', []):
        item = dict(file_item)
        if item.get('key') == 'data_input' and not item.get('extensions'):
            item['extensions'] = '.xls,.xlsx,.csv,.tsv,.txt'
        input_files.append(item)

    param_properties = {}
    param_order = []
    for raw_item in config.get('param_items', []):
        key, item = normalize_param_item(raw_item)
        param_properties[key] = item
        param_order.append(key)

    example_data = []
    for raw_item in config.get('example_items', []):
        item = dict(raw_item)
        if item.get('key') == 'data_input':
            item['url'] = EXAMPLE_URL
        example_data.append(item)

    return {
        'title': config.get('tool_title') or TOOL_TITLE,
        'omics_category': 'scRNA',
        'description': 'ROE（Ratio of Observed to Expected）分析，用于评估细胞类型在不同分组条件下的富集或缺失程度，并生成热图和结果表。',
        'icon': PREVIEW_URL,
        'color': '#fa8c16',
        'func_category': '细胞组成分析',
        'status': 1,
        'sort': 0,
        'runner_type': basic.get('runner_type') or 'r_script',
        'script_path': SCRIPT_PATH,
        'env_type': basic.get('env_type') or 'system',
        'env_config': json.dumps(basic.get('env_config') or {}, ensure_ascii=False),
        'is_long_running': bool(basic.get('is_long_running', False)),
        'estimated_duration': 120,
        'input_schema': json.dumps({'files': input_files}, ensure_ascii=False),
        'param_schema': json.dumps(
            {'type': 'object', 'properties': param_properties, 'order': param_order},
            ensure_ascii=False,
        ),
        'output_config': json.dumps({'outputs': config.get('output_items', [])}, ensure_ascii=False),
        'example_data': json.dumps(example_data, ensure_ascii=False),
        'guide_doc': load_guide_doc(config),
        'video_url': basic.get('video_url') or '',
    }


def main() -> None:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f'Tool config not found: {CONFIG_PATH}')

    script_file = TOOLS_DIR / SCRIPT_PATH
    if not script_file.exists():
        raise FileNotFoundError(f'Tool script not found: {script_file}')

    preview_file = TOOL_ROOT / 'docs' / 'ROE.png'
    if not preview_file.exists():
        raise FileNotFoundError(f'Tool preview not found: {preview_file}')

    upsert_cloud_tool(load_tool_payload(), script_path=SCRIPT_PATH)


if __name__ == '__main__':
    main()
