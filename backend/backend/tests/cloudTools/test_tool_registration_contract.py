import json

import pytest

from backend.scripts import register_cellchat, register_rctd


@pytest.mark.parametrize(
    ('path', 'build'),
    [
        (register_rctd.CONFIG_PATH, register_rctd.build_payload),
        (register_cellchat.CONFIG_PATH, register_cellchat.load_tool_payload),
    ],
)
def test_reregistration_preserves_exported_tool_contract(path, build):
    config = json.loads(path.read_text(encoding='utf-8'))
    payload = build()
    params = json.loads(payload['param_schema'])
    output = json.loads(payload['output_config'])
    basic = config['basic_info']

    assert (payload['script_path'], payload['runner_type'], payload['env_type']) == (
        basic['script_path'], basic['runner_type'], basic['env_type'],
    )
    assert json.loads(payload['env_config']) == basic['env_config']
    assert json.loads(payload['input_schema'])['files'] == config['input_files']
    assert params['order'] == [item['key'] for item in config['param_items']]
    for item in config['param_items']:
        prop = params['properties'][item['key']]
        for key in ('default', 'minimum', 'maximum', 'required'):
            if key in item:
                assert prop[key] == item[key]
        if isinstance(item.get('enum'), str) and item['enum']:
            assert prop['enum'] == [value.strip() for value in item['enum'].split(',')]
    assert output['outputs'] == config['output_items']
    assert output.get('required_any', []) == config['output_required_any']
