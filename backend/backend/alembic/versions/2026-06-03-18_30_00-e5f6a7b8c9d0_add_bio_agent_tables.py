"""add bio agent tables

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-06-03 18:30:00

"""
from alembic import op
import sqlalchemy as sa

import backend.common.model


revision = 'e5f6a7b8c9d0'
down_revision = 'd4e5f6a7b8c9'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'bio_agent_thread',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False, comment='主键 ID'),
        sa.Column('user_id', sa.BigInteger(), nullable=False, comment='Owner user ID'),
        sa.Column('langgraph_thread_id', sa.String(length=128), nullable=False, comment='LangGraph checkpoint thread ID'),
        sa.Column('title', sa.String(length=256), nullable=False, comment='Thread title'),
        sa.Column('status', sa.String(length=32), nullable=False, comment='active/archived/failed'),
        sa.Column('current_run_id', sa.BigInteger(), nullable=True, comment='Current analysis run ID'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.PrimaryKeyConstraint('id'),
        comment='BioAgent conversation thread',
    )
    op.create_index(op.f('ix_bio_agent_thread_id'), 'bio_agent_thread', ['id'], unique=True)
    op.create_index(op.f('ix_bio_agent_thread_user_id'), 'bio_agent_thread', ['user_id'])
    op.create_index(op.f('ix_bio_agent_thread_status'), 'bio_agent_thread', ['status'])
    op.create_index('ix_bio_agent_thread_user_status', 'bio_agent_thread', ['user_id', 'status'])

    op.create_table(
        'bio_agent_message',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False, comment='主键 ID'),
        sa.Column('thread_id', sa.BigInteger(), nullable=False, comment='Thread ID'),
        sa.Column('role', sa.String(length=32), nullable=False, comment='user/assistant/system/tool'),
        sa.Column('content', backend.common.model.UniversalText(), nullable=False, comment='Message content'),
        sa.Column('event_type', sa.String(length=32), nullable=False, comment='text/status/decision/result/error'),
        sa.Column('metadata_json', sa.JSON(), nullable=True, comment='Structured metadata'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.PrimaryKeyConstraint('id'),
        comment='BioAgent message and event log',
    )
    op.create_index(op.f('ix_bio_agent_message_id'), 'bio_agent_message', ['id'], unique=True)
    op.create_index(op.f('ix_bio_agent_message_thread_id'), 'bio_agent_message', ['thread_id'])
    op.create_index('ix_bio_agent_message_thread_time', 'bio_agent_message', ['thread_id', 'created_time'])

    op.create_table(
        'bio_analysis_run',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False, comment='主键 ID'),
        sa.Column('user_id', sa.BigInteger(), nullable=False, comment='Owner user ID'),
        sa.Column('thread_id', sa.BigInteger(), nullable=False, comment='Thread ID'),
        sa.Column('analysis_type', sa.String(length=32), nullable=False, comment='scrna/spatial'),
        sa.Column('status', sa.String(length=32), nullable=False, comment='Analysis run status'),
        sa.Column('current_step_key', sa.String(length=64), nullable=True, comment='Current step key'),
        sa.Column('input_cloud_file_id', sa.BigInteger(), nullable=True, comment='Input cloud folder ID'),
        sa.Column('input_display_name', sa.String(length=255), nullable=True, comment='Input display name'),
        sa.Column('input_resolved_path', sa.String(length=1024), nullable=True, comment='Backend-only input path'),
        sa.Column('workspace_path', sa.String(length=1024), nullable=True, comment='Run workspace path'),
        sa.Column('plan_json', sa.JSON(), nullable=True, comment='Validated analysis plan'),
        sa.Column('dataset_profile_json', sa.JSON(), nullable=True, comment='Dataset profile'),
        sa.Column('pending_decision_json', sa.JSON(), nullable=True, comment='Pending HITL decision'),
        sa.Column('result_summary_json', sa.JSON(), nullable=True, comment='Run result summary'),
        sa.Column('archived_cloud_file_ids_json', sa.JSON(), nullable=True, comment='Archived cloud file IDs'),
        sa.Column('last_error', backend.common.model.UniversalText(), nullable=True, comment='Last error message'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.PrimaryKeyConstraint('id'),
        comment='BioAgent analysis run',
    )
    op.create_index(op.f('ix_bio_analysis_run_id'), 'bio_analysis_run', ['id'], unique=True)
    op.create_index(op.f('ix_bio_analysis_run_user_id'), 'bio_analysis_run', ['user_id'])
    op.create_index(op.f('ix_bio_analysis_run_thread_id'), 'bio_analysis_run', ['thread_id'])
    op.create_index(op.f('ix_bio_analysis_run_status'), 'bio_analysis_run', ['status'])
    op.create_index('ix_bio_analysis_run_user_status', 'bio_analysis_run', ['user_id', 'status'])
    op.create_index('ix_bio_analysis_run_thread_status', 'bio_analysis_run', ['thread_id', 'status'])

    op.create_table(
        'bio_analysis_step',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False, comment='主键 ID'),
        sa.Column('run_id', sa.BigInteger(), nullable=False, comment='Analysis run ID'),
        sa.Column('step_key', sa.String(length=64), nullable=False, comment='Step key'),
        sa.Column('step_order', sa.Integer(), nullable=False, comment='Step order'),
        sa.Column('status', sa.String(length=32), nullable=False, comment='Step status'),
        sa.Column('tool_name', sa.String(length=128), nullable=True, comment='Tool name'),
        sa.Column('params_json', sa.JSON(), nullable=True, comment='Step parameters'),
        sa.Column('result_json', sa.JSON(), nullable=True, comment='Step result'),
        sa.Column('logs_summary', backend.common.model.UniversalText(), nullable=True, comment='Logs summary'),
        sa.Column('started_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='Started time'),
        sa.Column('completed_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='Completed time'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.PrimaryKeyConstraint('id'),
        comment='BioAgent analysis step',
    )
    op.create_index(op.f('ix_bio_analysis_step_id'), 'bio_analysis_step', ['id'], unique=True)
    op.create_index(op.f('ix_bio_analysis_step_run_id'), 'bio_analysis_step', ['run_id'])
    op.create_index(op.f('ix_bio_analysis_step_status'), 'bio_analysis_step', ['status'])
    op.create_index('ix_bio_analysis_step_run_order', 'bio_analysis_step', ['run_id', 'step_order'])

    op.create_table(
        'bio_tool_call',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False, comment='主键 ID'),
        sa.Column('run_id', sa.BigInteger(), nullable=False, comment='Analysis run ID'),
        sa.Column('step_id', sa.BigInteger(), nullable=False, comment='Analysis step ID'),
        sa.Column('tool_name', sa.String(length=128), nullable=False, comment='Tool name'),
        sa.Column('tool_version', sa.String(length=64), nullable=False, comment='Tool version'),
        sa.Column('manifest_snapshot_json', sa.JSON(), nullable=False, comment='Tool manifest snapshot'),
        sa.Column('params_json', sa.JSON(), nullable=True, comment='Tool parameters'),
        sa.Column('celery_task_id', sa.String(length=128), nullable=True, comment='Celery task ID'),
        sa.Column('process_id', sa.Integer(), nullable=True, comment='Subprocess PID'),
        sa.Column('status', sa.String(length=32), nullable=False, comment='Tool call status'),
        sa.Column('stdout_path', sa.String(length=1024), nullable=True, comment='Stdout path'),
        sa.Column('stderr_path', sa.String(length=1024), nullable=True, comment='Stderr path'),
        sa.Column('result_paths_json', sa.JSON(), nullable=True, comment='Result paths'),
        sa.Column('error_message', backend.common.model.UniversalText(), nullable=True, comment='Error message'),
        sa.Column('started_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='Started time'),
        sa.Column('completed_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='Completed time'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.PrimaryKeyConstraint('id'),
        comment='BioAgent tool call',
    )
    op.create_index(op.f('ix_bio_tool_call_id'), 'bio_tool_call', ['id'], unique=True)
    op.create_index(op.f('ix_bio_tool_call_run_id'), 'bio_tool_call', ['run_id'])
    op.create_index(op.f('ix_bio_tool_call_step_id'), 'bio_tool_call', ['step_id'])
    op.create_index(op.f('ix_bio_tool_call_status'), 'bio_tool_call', ['status'])
    op.create_index(op.f('ix_bio_tool_call_celery_task_id'), 'bio_tool_call', ['celery_task_id'])
    op.create_index('ix_bio_tool_call_run_status', 'bio_tool_call', ['run_id', 'status'])

    op.create_table(
        'bio_agent_audit_log',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False, comment='主键 ID'),
        sa.Column('user_id', sa.BigInteger(), nullable=False, comment='Owner user ID'),
        sa.Column('action_type', sa.String(length=64), nullable=False, comment='Action type'),
        sa.Column('thread_id', sa.BigInteger(), nullable=True, comment='Thread ID'),
        sa.Column('run_id', sa.BigInteger(), nullable=True, comment='Analysis run ID'),
        sa.Column('payload_json', sa.JSON(), nullable=True, comment='Audit payload'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.PrimaryKeyConstraint('id'),
        comment='BioAgent audit log',
    )
    op.create_index(op.f('ix_bio_agent_audit_log_id'), 'bio_agent_audit_log', ['id'], unique=True)
    op.create_index(op.f('ix_bio_agent_audit_log_user_id'), 'bio_agent_audit_log', ['user_id'])
    op.create_index(op.f('ix_bio_agent_audit_log_thread_id'), 'bio_agent_audit_log', ['thread_id'])
    op.create_index(op.f('ix_bio_agent_audit_log_run_id'), 'bio_agent_audit_log', ['run_id'])
    op.create_index('ix_bio_agent_audit_run_time', 'bio_agent_audit_log', ['run_id', 'created_time'])


def downgrade():
    op.drop_index('ix_bio_agent_audit_run_time', table_name='bio_agent_audit_log')
    op.drop_index(op.f('ix_bio_agent_audit_log_run_id'), table_name='bio_agent_audit_log')
    op.drop_index(op.f('ix_bio_agent_audit_log_thread_id'), table_name='bio_agent_audit_log')
    op.drop_index(op.f('ix_bio_agent_audit_log_user_id'), table_name='bio_agent_audit_log')
    op.drop_index(op.f('ix_bio_agent_audit_log_id'), table_name='bio_agent_audit_log')
    op.drop_table('bio_agent_audit_log')

    op.drop_index('ix_bio_tool_call_run_status', table_name='bio_tool_call')
    op.drop_index(op.f('ix_bio_tool_call_celery_task_id'), table_name='bio_tool_call')
    op.drop_index(op.f('ix_bio_tool_call_status'), table_name='bio_tool_call')
    op.drop_index(op.f('ix_bio_tool_call_step_id'), table_name='bio_tool_call')
    op.drop_index(op.f('ix_bio_tool_call_run_id'), table_name='bio_tool_call')
    op.drop_index(op.f('ix_bio_tool_call_id'), table_name='bio_tool_call')
    op.drop_table('bio_tool_call')

    op.drop_index('ix_bio_analysis_step_run_order', table_name='bio_analysis_step')
    op.drop_index(op.f('ix_bio_analysis_step_status'), table_name='bio_analysis_step')
    op.drop_index(op.f('ix_bio_analysis_step_run_id'), table_name='bio_analysis_step')
    op.drop_index(op.f('ix_bio_analysis_step_id'), table_name='bio_analysis_step')
    op.drop_table('bio_analysis_step')

    op.drop_index('ix_bio_analysis_run_thread_status', table_name='bio_analysis_run')
    op.drop_index('ix_bio_analysis_run_user_status', table_name='bio_analysis_run')
    op.drop_index(op.f('ix_bio_analysis_run_status'), table_name='bio_analysis_run')
    op.drop_index(op.f('ix_bio_analysis_run_thread_id'), table_name='bio_analysis_run')
    op.drop_index(op.f('ix_bio_analysis_run_user_id'), table_name='bio_analysis_run')
    op.drop_index(op.f('ix_bio_analysis_run_id'), table_name='bio_analysis_run')
    op.drop_table('bio_analysis_run')

    op.drop_index('ix_bio_agent_message_thread_time', table_name='bio_agent_message')
    op.drop_index(op.f('ix_bio_agent_message_thread_id'), table_name='bio_agent_message')
    op.drop_index(op.f('ix_bio_agent_message_id'), table_name='bio_agent_message')
    op.drop_table('bio_agent_message')

    op.drop_index('ix_bio_agent_thread_user_status', table_name='bio_agent_thread')
    op.drop_index(op.f('ix_bio_agent_thread_status'), table_name='bio_agent_thread')
    op.drop_index(op.f('ix_bio_agent_thread_user_id'), table_name='bio_agent_thread')
    op.drop_index(op.f('ix_bio_agent_thread_id'), table_name='bio_agent_thread')
    op.drop_table('bio_agent_thread')

