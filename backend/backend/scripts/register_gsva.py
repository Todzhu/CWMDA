"""Register GSVA as an analysis tool.

Run from the backend repo root:
    python backend/scripts/register_gsva.py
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


TOOL_ROOT = TOOLS_DIR / 'scRNA' / 'gsva'
CONFIG_PATH = TOOL_ROOT / 'docs' / 'gsva_tool_config.json'
README_PATH = TOOL_ROOT / 'docs' / 'README.md'
TOOL_TITLE = 'GSVA 通路活性分析'
SCRIPT_PATH = 'scRNA/gsva/run_gsva.R'
PREVIEW_URL = '/api/v1/sys/analysis-tools/tools/data/scRNA/gsva/docs/preview.svg'


def normalize_param_item(raw_item: dict) -> tuple[str, dict]:
    return _normalize_param_item(
        raw_item,
        default_file_key_by_widget={'metadata_column_select': 'input'},
    )


def load_guide_doc(config: dict) -> str:
    if README_PATH.exists():
        return README_PATH.read_text(encoding='utf-8').strip()
    return config.get('basic_info', {}).get('guide_doc') or ''


def load_tool_payload() -> dict:
    config = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
    basic = config['basic_info']

    input_files = [dict(file_item) for file_item in config.get('input_files', [])]

    param_properties = {}
    param_order = []
    for raw_item in config.get('param_items', []):
        key, item = normalize_param_item(raw_item)
        param_properties[key] = item
        param_order.append(key)

    return {
        'title': config.get('tool_title') or TOOL_TITLE,
        'omics_category': 'scRNA',
        'description': 'GSVA 通路活性分析，基于 Seurat 对象计算不同分组的通路活性评分，并输出热图和差异通路结果。',
        'icon': PREVIEW_URL,
        'color': '#0ea5e9',
        'func_category': '通路富集分析',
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
        'example_data': json.dumps(config.get('example_items', []), ensure_ascii=False),
        'guide_doc': load_guide_doc(config),
        'video_url': basic.get('video_url') or '',
    }


def main() -> None:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f'Tool config not found: {CONFIG_PATH}')
    if not (TOOLS_DIR / SCRIPT_PATH).exists():
        raise FileNotFoundError(f'Tool script not found: {TOOLS_DIR / SCRIPT_PATH}')

    upsert_cloud_tool(load_tool_payload(), script_path=SCRIPT_PATH)


if __name__ == '__main__':
    main()
