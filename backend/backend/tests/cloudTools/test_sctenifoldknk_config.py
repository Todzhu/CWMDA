import json
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
CONFIG_PATH = (
    REPO_ROOT
    / 'tools'
    / 'scRNA'
    / 'scTenifoldKnk'
    / 'docs'
    / 'scTenifoldKnk_tool_config.json'
)


def test_celltype_filter_is_optional_and_conditionally_required() -> None:
    config = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
    parameters = {item['key']: item for item in config['param_items']}

    assert parameters['celltype_col']['required'] is False
    assert parameters['celltype']['required'] is False
    assert parameters['celltype']['depends_on'] == 'celltype_col'
    assert parameters['celltype']['required_when'] == 'celltype_col'


def test_tool_uses_the_spatial_conda_environment() -> None:
    config = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
    basic_info = config['basic_info']

    assert basic_info['env_type'] == 'conda'
    assert basic_info['env_config'] == {
        'conda_path': '/home/ztt/mambaforge/bin/conda',
        'executable': '/home/ztt/mambaforge/envs/spatial/bin/Rscript',
        'env_name': 'spatial',
    }
