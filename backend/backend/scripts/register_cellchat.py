"""Register CellChat as an analysis tool.

Run from the backend repo root:
    python backend/scripts/register_cellchat.py
"""

from __future__ import annotations

from backend.core.path_conf import TOOLS_DIR
from backend.scripts._tool_registrar import load_tool_contract, upsert_cloud_tool


CONFIG_PATH = TOOLS_DIR / 'scRNA' / 'cellchat' / 'docs' / 'cellchat_tool_config.json'
PREVIEW_URL = '/api/v1/sys/analysis-tools/tools/data/scRNA/cellchat/docs/preview.png'


def load_tool_payload() -> dict:
    return {
        **load_tool_contract(CONFIG_PATH),
        'omics_category': 'scRNA',
        'description': '基于 CellChat 的细胞间通讯分析工具，支持单组通讯网络推断和双组通讯差异比较。',
        'icon': PREVIEW_URL,
        'color': '#1890ff',
        'func_category': '细胞通讯分析',
        'status': 1,
        'sort': 0,
        'estimated_duration': 900,
    }


def main() -> None:
    payload = load_tool_payload()
    script_file = TOOLS_DIR / payload['script_path']
    if not script_file.is_file():
        raise FileNotFoundError(f'Tool script not found: {script_file}')
    upsert_cloud_tool(payload)


if __name__ == '__main__':
    main()
