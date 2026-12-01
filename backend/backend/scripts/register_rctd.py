"""Register RCTD as an analysis tool.

Run from the backend repo root:
    python backend/scripts/register_rctd.py
"""

from __future__ import annotations

from backend.core.path_conf import TOOLS_DIR
from backend.scripts._tool_registrar import load_tool_contract, upsert_cloud_tool


CONFIG_PATH = TOOLS_DIR / 'spatial' / 'rctd' / 'docs' / 'rctd_tool_config.json'


def build_payload() -> dict:
    return {
        **load_tool_contract(CONFIG_PATH),
        'omics_category': 'spatial',
        'description': '基于 RCTD (spacexr) 的空间转录组细胞类型反卷积工具，利用单细胞参考数据推断空间 spot/cell 的细胞类型组成比例。',
        'icon': 'mdi:radar',
        'color': '#722ed1',
        'func_category': '空间分析',
        'status': 1,
        'sort': 0,
        'estimated_duration': 1200,
    }


def main() -> None:
    payload = build_payload()
    script_file = TOOLS_DIR / payload['script_path']
    if not script_file.is_file():
        raise FileNotFoundError(f'Tool script not found: {script_file}')
    upsert_cloud_tool(payload)


if __name__ == '__main__':
    main()
