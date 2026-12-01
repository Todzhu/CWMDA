"""Register Monocle2 as an analysis tool.

Run from the backend repo root:
    python backend/scripts/register_monocle2.py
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


TOOL_ROOT = TOOLS_DIR / 'scRNA' / 'monocle'
CONFIG_PATH = TOOL_ROOT / 'docs' / 'monocle_tool_config.json'
README_PATH = TOOL_ROOT / 'docs' / 'README.md'
TOOL_TITLE = 'Monocle2 拟时序分析'
SCRIPT_PATH = 'scRNA/monocle/scripts/monocle2.R'
PREVIEW_URL = '/api/v1/sys/analysis-tools/tools/data/scRNA/monocle/docs/preview.png'


def infer_schema_type(key: str, item: dict, type_widget: list) -> str | None:
    schema_type = type_widget[0] if type_widget else item.get('type')
    if key in {
        'min_cells',
        'num_dim',
        'root_state',
        'top_genes',
        'num_clusters',
        'branch_point',
        'beam_cores',
        'beam_top_genes',
    }:
        return 'integer'
    if key == 'run_beam':
        return 'boolean'
    return schema_type


def normalize_param_item(raw_item: dict) -> tuple[str, dict]:
    return _normalize_param_item(
        raw_item,
        int_for_integer_number=True,
        schema_type_resolver=infer_schema_type,
    )


def build_output_items(config_outputs: list[dict]) -> list[dict]:
    outputs = {item['key']: dict(item) for item in config_outputs if item.get('key')}
    extras = [
        {'key': 'genes_in_pseudotime', 'path': 'genes_in_pseudotime.png', 'type': 'image', 'title': '基因沿 Pseudotime 表达'},
        {'key': 'ordering_genes', 'path': 'ordering_genes.png', 'type': 'image', 'title': '排序基因质控图'},
        {'key': 'pseudotime_diff_genes', 'path': 'pseudotime_diff_genes.tsv', 'type': 'table', 'title': 'Pseudotime 差异基因'},
        {'key': 'beam_results', 'path': 'beam_results.tsv', 'type': 'table', 'title': 'BEAM 分析结果'},
        {'key': 'beam_heatmap', 'path': 'beam_heatmap.png', 'type': 'image', 'title': 'BEAM 分支热图'},
        {'key': 'beam_gene_clusters', 'path': 'beam_gene_clusters.tsv', 'type': 'table', 'title': 'BEAM 基因聚类'},
        {'key': 'beam_genes_pseudotime', 'path': 'beam_genes_pseudotime.png', 'type': 'image', 'title': 'BEAM 基因表达曲线'},
    ]
    for item in extras:
        outputs.setdefault(item['key'], item)
    return list(outputs.values())


def load_tool_payload() -> dict:
    config = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
    basic = config.get('basic_info') or {}

    input_files = []
    for raw_item in config.get('input_files', []):
        item = dict(raw_item)
        if item.get('key') == 'input':
            item['extensions'] = '.rds'
        input_files.append(item)

    param_properties = {}
    param_order = []
    for raw_item in config.get('param_items', []):
        key, item = normalize_param_item(raw_item)
        param_properties[key] = item
        param_order.append(key)

    guide_doc = README_PATH.read_text(encoding='utf-8') if README_PATH.exists() else basic.get('guide_doc') or ''

    return {
        'title': config.get('tool_title') or TOOL_TITLE,
        'omics_category': 'scRNA',
        'description': '基于 Monocle2 的单细胞拟时序分析工具，支持轨迹推断、Pseudotime 分析和 BEAM 分支分析。',
        'icon': PREVIEW_URL,
        'color': '#13c2c2',
        'func_category': '发育轨迹分析',
        'status': 1,
        'sort': 0,
        'runner_type': 'r_script',
        'script_path': SCRIPT_PATH,
        'env_type': basic.get('env_type') or 'system',
        'env_config': json.dumps(basic.get('env_config') or {'executable': 'Rscript'}, ensure_ascii=False),
        'is_long_running': bool(config.get('is_long_running', True)),
        'estimated_duration': int(config.get('estimated_duration') or 300),
        'input_schema': json.dumps({'files': input_files}, ensure_ascii=False),
        'param_schema': json.dumps(
            {'type': 'object', 'properties': param_properties, 'order': param_order},
            ensure_ascii=False,
        ),
        'output_config': json.dumps({'outputs': build_output_items(config.get('output_items', []))}, ensure_ascii=False),
        'example_data': json.dumps(config.get('example_items', []), ensure_ascii=False),
        'guide_doc': guide_doc,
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
