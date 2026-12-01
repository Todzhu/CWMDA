import json
import math
import re


def validate_input_files(schema, input_files: dict[str, str], *, edited_tables: set[str]) -> None:
    if isinstance(schema, str):
        schema = json.loads(schema)
    slots = schema.get('files', []) if isinstance(schema, dict) else schema or []
    for slot in slots:
        if not isinstance(slot, dict) or not slot.get('key'):
            continue
        key = slot['key']
        path = input_files.get(key)
        if not path:
            if slot.get('required'):
                raise ValueError(f'缺少必填的输入文件: {key}')
            continue
        extensions = slot.get('extensions') or []
        if isinstance(extensions, str):
            extensions = extensions.split(',')
        suffixes = tuple('.' + ext.strip().lower().lstrip('.') for ext in extensions if ext.strip())
        if not suffixes or path.lower().endswith(suffixes):
            continue
        # The editor transmits delimited text under a .csv filename, including TSV/TXT edits.
        if key in edited_tables and path.lower().endswith('.csv') and {'.tsv', '.txt'}.intersection(suffixes):
            continue
        raise ValueError(f'{slot.get("label") or key} 需要 {", ".join(suffixes)} 格式的文件')


def validate_tool_arguments(tool, input_files: dict, params: dict) -> None:
    """Keep script arguments inside the tool's declared input and parameter schema."""
    input_schema = getattr(tool, 'input_schema', None) or {}
    param_schema = getattr(tool, 'param_schema', None) or {}
    if isinstance(input_schema, str):
        input_schema = json.loads(input_schema)
    if isinstance(param_schema, str):
        param_schema = json.loads(param_schema)
    files = input_schema.get('files', []) if isinstance(input_schema, dict) else input_schema
    file_keys = {item['key'] for item in files if isinstance(item, dict) and item.get('key')}
    properties = param_schema.get('properties', {}) if isinstance(param_schema, dict) else param_schema
    if isinstance(properties, list):
        properties = {item['key']: item for item in properties if isinstance(item, dict) and item.get('key')}
    required = param_schema.get('required', []) if isinstance(param_schema, dict) else []
    def has_value(value):
        return value is not None and (not isinstance(value, str) or bool(value.strip()))

    for key, spec in properties.items():
        dependency = spec.get('required_when')
        dependent_value = params.get(dependency, properties.get(dependency, {}).get('default'))
        if spec.get('required') or key in required or (dependency and has_value(dependent_value)):
            if not has_value(params.get(key, spec.get('default'))):
                raise ValueError(f'缺少必填分析参数: {key}')
    reserved = file_keys | set(input_files) | {'outdir'}
    for key in input_files:
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*', key) or key == 'outdir':
            raise ValueError(f'无效的输入文件参数: {key}')
        if file_keys and key not in file_keys:
            raise ValueError(f'未知的输入文件参数: {key}')
    for key, value in params.items():
        if key in reserved or key not in properties:
            raise ValueError(f'不允许的分析参数: {key}')
        if value is None or value == '':
            continue
        spec = properties[key]
        kind = spec.get('type', 'string')
        if kind in {'integer', 'int', 'number', 'float'}:
            try:
                number = float(value) if not isinstance(value, bool) else math.nan
            except (ValueError, TypeError):
                raise ValueError(f'参数 {key} 必须是数值') from None
            if not math.isfinite(number) or (kind in {'integer', 'int'} and not number.is_integer()):
                raise ValueError(f'参数 {key} 的数值无效')
            if 'minimum' in spec and number < float(spec['minimum']):
                raise ValueError(f'参数 {key} 不能小于 {spec["minimum"]}')
            if 'maximum' in spec and number > float(spec['maximum']):
                raise ValueError(f'参数 {key} 不能大于 {spec["maximum"]}')
        elif kind == 'boolean':
            if not isinstance(value, bool):
                raise ValueError(f'参数 {key} 必须是布尔值')
        elif not isinstance(value, str):
            raise ValueError(f'参数 {key} 必须是字符串')
        if 'enum' in spec and value not in spec['enum']:
            raise ValueError(f'参数 {key} 不在允许的选项中')
