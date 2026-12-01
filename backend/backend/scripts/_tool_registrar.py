"""Shared helpers for registering analysis tools into cloud_tool."""

from __future__ import annotations

import json

from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text

from backend.database.sync_db import create_sync_database_url


def build_database_url() -> str:
    return create_sync_database_url().render_as_string(hide_password=False)


def coerce_default(value: Any, schema_type: str | None) -> Any:
    if value == '':
        return value
    if schema_type == 'boolean':
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {'1', 'true', 'yes', 'y'}
    if schema_type == 'integer':
        try:
            return int(value)
        except (TypeError, ValueError):
            return value
    if schema_type == 'number':
        try:
            return float(value)
        except (TypeError, ValueError):
            return value
    return value


def normalize_param_item(
    raw_item: dict,
    *,
    int_for_integer_number: bool = False,
    default_file_key_by_widget: dict[str, str] | None = None,
    schema_type_resolver: Callable[[str, dict, list], str | None] | None = None,
) -> tuple[str, dict]:
    item = dict(raw_item)
    key = item.pop('key')
    type_widget = item.pop('typeWidget', None) or []

    schema_type = (
        schema_type_resolver(key, item, type_widget)
        if schema_type_resolver is not None
        else (type_widget[0] if type_widget else item.get('type'))
    )
    if schema_type:
        item['type'] = schema_type
    if len(type_widget) > 1:
        widget = type_widget[1]
        item['widget'] = (
            'int'
            if int_for_integer_number and schema_type == 'integer' and widget == 'number'
            else widget
        )

    enum_value = item.get('enum')
    if enum_value == '':
        item.pop('enum')
    elif isinstance(enum_value, str):
        item['enum'] = [value.strip() for value in enum_value.split(',') if value.strip()]

    if 'default' in item:
        item['default'] = coerce_default(item['default'], schema_type)

    if default_file_key_by_widget:
        widget_name = item.get('widget')
        if widget_name in default_file_key_by_widget:
            item['fileKey'] = item.get('fileKey') or default_file_key_by_widget[widget_name]

    return key, item


def load_tool_contract(config_path: Path) -> dict[str, Any]:
    """Translate the exported tool config to the fields stored by cloud_tool."""
    config = json.loads(config_path.read_text(encoding='utf-8'))
    basic = config['basic_info']
    properties = dict(normalize_param_item(item, int_for_integer_number=True) for item in config['param_items'])
    output = {'outputs': config['output_items']}
    if config.get('output_required_any'):
        output['required_any'] = config['output_required_any']

    return {
        'title': config['tool_title'],
        'runner_type': basic['runner_type'],
        'script_path': basic['script_path'],
        'env_type': basic['env_type'],
        'env_config': json.dumps(basic['env_config'], ensure_ascii=False),
        'is_long_running': bool(basic['is_long_running']),
        'input_schema': json.dumps({'files': config['input_files']}, ensure_ascii=False),
        'param_schema': json.dumps(
            {'type': 'object', 'properties': properties, 'order': list(properties)}, ensure_ascii=False,
        ),
        'output_config': json.dumps(output, ensure_ascii=False),
        'example_data': json.dumps(config['example_items'], ensure_ascii=False),
        'guide_doc': basic['guide_doc'],
        'video_url': basic.get('video_url') or '',
    }


def upsert_cloud_tool(payload: dict[str, Any], *, script_path: str | None = None) -> None:
    target_script_path = script_path or payload['script_path']
    engine = create_engine(build_database_url())

    with engine.begin() as conn:
        row = conn.execute(
            text('SELECT id FROM cloud_tool WHERE title = :title OR script_path = :script_path LIMIT 1'),
            {'title': payload['title'], 'script_path': target_script_path},
        ).fetchone()

        if row:
            conn.execute(
                text("""
                    UPDATE cloud_tool
                    SET title = :title,
                        omics_category = :omics_category,
                        description = :description,
                        icon = :icon,
                        color = :color,
                        func_category = :func_category,
                        status = :status,
                        sort = :sort,
                        runner_type = :runner_type,
                        script_path = :script_path,
                        env_type = :env_type,
                        env_config = :env_config,
                        is_long_running = :is_long_running,
                        estimated_duration = :estimated_duration,
                        input_schema = :input_schema,
                        param_schema = :param_schema,
                        output_config = :output_config,
                        example_data = :example_data,
                        guide_doc = :guide_doc,
                        video_url = :video_url
                    WHERE id = :id
                """),
                {**payload, 'id': row[0]},
            )
            print(f"[OK] Updated {payload['title']} (ID={row[0]})")
            return

        result = conn.execute(
            text("""
                INSERT INTO cloud_tool (
                    title, omics_category, description, icon, color,
                    func_category, status, sort, views, stars,
                    runner_type, script_path,
                    env_type, env_config,
                    is_long_running, estimated_duration,
                    input_schema, param_schema, output_config,
                    example_data, guide_doc, video_url,
                    created_time
                ) VALUES (
                    :title, :omics_category, :description, :icon, :color,
                    :func_category, :status, :sort, 0, 0,
                    :runner_type, :script_path,
                    :env_type, :env_config,
                    :is_long_running, :estimated_duration,
                    :input_schema, :param_schema, :output_config,
                    :example_data, :guide_doc, :video_url,
                    NOW()
                )
            """),
            payload,
        )
        print(f"[OK] Registered {payload['title']} (ID={result.lastrowid})")
