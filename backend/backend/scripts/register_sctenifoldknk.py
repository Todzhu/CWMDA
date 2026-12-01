"""Register scTenifoldKnk as an analysis tool.

Run from the backend repo root:
    python backend/scripts/register_sctenifoldknk.py
"""

from __future__ import annotations

import json

from backend.core.path_conf import TOOLS_DIR
from backend.scripts._tool_registrar import build_database_url, upsert_cloud_tool


CONFIG_PATH = TOOLS_DIR / 'scRNA' / 'scTenifoldKnk' / 'docs' / 'scTenifoldKnk_tool_config.json'
README_PATH = TOOLS_DIR / 'scRNA' / 'scTenifoldKnk' / 'docs' / 'README.md'
TOOL_TITLE = 'scTenifoldKnk 虚拟基因敲除分析'
SCRIPT_PATH = 'scRNA/scTenifoldKnk/scripts/scTenifoldKnk.R'
PREVIEW_URL = '/api/v1/sys/analysis-tools/tools/data/scRNA/scTenifoldKnk/docs/preview.png'


def load_tool_payload() -> dict:
    config = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
    basic = config['basic_info']
    param_properties = {}
    param_order = []
    for item in config.get('param_items', []):
        item = dict(item)
        key = item.pop('key')
        type_widget = item.pop('typeWidget', None) or []
        if type_widget:
            item['type'] = type_widget[0]
        if len(type_widget) > 1:
            item['widget'] = type_widget[1]
        if item.get('enum') == '':
            item.pop('enum')
        param_properties[key] = item
        param_order.append(key)

    return {
        'title': TOOL_TITLE,
        'omics_category': 'scRNA',
        'description': '基于 scTenifoldKnk 的单细胞虚拟基因敲除分析，模拟目标基因敲除后的调控扰动并输出差异调控基因和可视化结果。',
        'icon': PREVIEW_URL,
        'color': '#13c2c2',
        'func_category': '高级分析',
        'status': 1,
        'sort': 0,
        'runner_type': basic.get('runner_type') or 'r_script',
        'script_path': basic.get('script_path') or SCRIPT_PATH,
        'env_type': basic.get('env_type') or 'system',
        'env_config': json.dumps(basic.get('env_config') or {}, ensure_ascii=False),
        'is_long_running': bool(basic.get('is_long_running', True)),
        'estimated_duration': 900,
        'input_schema': json.dumps({'files': config.get('input_files', [])}, ensure_ascii=False),
        'param_schema': json.dumps(
            {'type': 'object', 'properties': param_properties, 'order': param_order},
            ensure_ascii=False,
        ),
        'output_config': json.dumps({'outputs': config.get('output_items', [])}, ensure_ascii=False),
        'example_data': json.dumps(config.get('example_items', []), ensure_ascii=False),
        'guide_doc': README_PATH.read_text(encoding='utf-8') if README_PATH.exists() else basic.get('guide_doc') or '',
        'video_url': basic.get('video_url') or '',
    }


def main() -> None:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f'Tool config not found: {CONFIG_PATH}')

    script_file = TOOLS_DIR / SCRIPT_PATH
    if not script_file.exists():
        raise FileNotFoundError(f'Tool script not found: {script_file}')

    upsert_cloud_tool(load_tool_payload(), script_path=SCRIPT_PATH)


if __name__ == '__main__':
    main()
