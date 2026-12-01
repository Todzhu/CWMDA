"""add bio agent protocol foundation

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-06-05 11:20:00

"""
from alembic import op
import sqlalchemy as sa

import backend.common.model


revision = 'f6a7b8c9d0e1'
down_revision = 'e5f6a7b8c9d0'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'bio_agent_project',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False, comment='主键 ID'),
        sa.Column('user_id', sa.BigInteger(), nullable=False, comment='用户 ID'),
        sa.Column('name', sa.String(length=200), nullable=False, comment='项目名称'),
        sa.Column('description', sa.Text(), nullable=True, comment='项目描述'),
        sa.Column('analysis_type', sa.String(length=64), nullable=False, comment='分析类型'),
        sa.Column('status', sa.String(length=32), nullable=False, comment='状态'),
        sa.Column('settings_json', sa.JSON(), nullable=True, comment='项目设置 JSON'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.PrimaryKeyConstraint('id'),
        comment='BioAgent project',
    )
    op.create_index(op.f('ix_bio_agent_project_id'), 'bio_agent_project', ['id'], unique=True)
    op.create_index(op.f('ix_bio_agent_project_user_id'), 'bio_agent_project', ['user_id'])
    op.create_index(op.f('ix_bio_agent_project_status'), 'bio_agent_project', ['status'])

    op.add_column(
        'bio_agent_thread',
        sa.Column('project_id', sa.BigInteger(), nullable=True, comment='Optional BioAgent project ID'),
    )
    op.create_index(op.f('ix_bio_agent_thread_project_id'), 'bio_agent_thread', ['project_id'])
    op.create_foreign_key(
        'fk_bio_agent_thread_project_id',
        'bio_agent_thread',
        'bio_agent_project',
        ['project_id'],
        ['id'],
        ondelete='SET NULL',
    )

    op.add_column(
        'bio_analysis_run',
        sa.Column('project_id', sa.BigInteger(), nullable=True, comment='Optional BioAgent project ID'),
    )
    op.add_column(
        'bio_analysis_run',
        sa.Column('input_cloud_file_ids_json', sa.JSON(), nullable=True, comment='Input cloud file IDs'),
    )
    op.add_column(
        'bio_analysis_run',
        sa.Column('input_type', sa.String(length=64), nullable=True, comment='Input type'),
    )
    op.add_column(
        'bio_analysis_run',
        sa.Column('input_profile_json', sa.JSON(), nullable=True, comment='Input profile'),
    )
    op.add_column(
        'bio_analysis_run',
        sa.Column('sop_profile_json', sa.JSON(), nullable=True, comment='SOP profile'),
    )
    op.add_column(
        'bio_analysis_run',
        sa.Column('rag_context_json', sa.JSON(), nullable=True, comment='RAG context'),
    )
    op.create_index(op.f('ix_bio_analysis_run_project_id'), 'bio_analysis_run', ['project_id'])
    op.create_foreign_key(
        'fk_bio_analysis_run_project_id',
        'bio_analysis_run',
        'bio_agent_project',
        ['project_id'],
        ['id'],
        ondelete='SET NULL',
    )

    op.add_column(
        'bio_analysis_step',
        sa.Column('decision_json', sa.JSON(), nullable=True, comment='暂停决策 JSON'),
    )
    op.add_column(
        'bio_analysis_step',
        sa.Column('artifacts_json', sa.JSON(), nullable=True, comment='步骤产物 JSON'),
    )

    op.create_table(
        'bio_agent_artifact',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False, comment='主键 ID'),
        sa.Column('user_id', sa.BigInteger(), nullable=False, comment='用户 ID'),
        sa.Column('run_id', sa.BigInteger(), nullable=False, comment='运行 ID'),
        sa.Column('step_id', sa.BigInteger(), nullable=True, comment='步骤 ID'),
        sa.Column('step_key', sa.String(length=80), nullable=False, comment='步骤 key'),
        sa.Column('artifact_type', sa.String(length=32), nullable=False, comment='产物类型'),
        sa.Column('name', sa.String(length=200), nullable=False, comment='展示名称'),
        sa.Column('relative_path', sa.String(length=500), nullable=False, comment='工作目录相对路径'),
        sa.Column('absolute_path', sa.String(length=1000), nullable=False, comment='服务器绝对路径'),
        sa.Column('mime_type', sa.String(length=120), nullable=True, comment='MIME 类型'),
        sa.Column('size', sa.BigInteger(), nullable=True, comment='文件大小'),
        sa.Column('metadata_json', sa.JSON(), nullable=True, comment='产物元数据 JSON'),
        sa.Column('summary', sa.Text(), nullable=True, comment='摘要'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.ForeignKeyConstraint(['run_id'], ['bio_analysis_run.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['step_id'], ['bio_analysis_step.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        comment='BioAgent artifact',
    )
    op.create_index(op.f('ix_bio_agent_artifact_id'), 'bio_agent_artifact', ['id'], unique=True)
    op.create_index(op.f('ix_bio_agent_artifact_user_id'), 'bio_agent_artifact', ['user_id'])
    op.create_index(op.f('ix_bio_agent_artifact_run_id'), 'bio_agent_artifact', ['run_id'])
    op.create_index(op.f('ix_bio_agent_artifact_step_id'), 'bio_agent_artifact', ['step_id'])


def downgrade():
    op.drop_index(op.f('ix_bio_agent_artifact_step_id'), table_name='bio_agent_artifact')
    op.drop_index(op.f('ix_bio_agent_artifact_run_id'), table_name='bio_agent_artifact')
    op.drop_index(op.f('ix_bio_agent_artifact_user_id'), table_name='bio_agent_artifact')
    op.drop_index(op.f('ix_bio_agent_artifact_id'), table_name='bio_agent_artifact')
    op.drop_table('bio_agent_artifact')

    op.drop_column('bio_analysis_step', 'artifacts_json')
    op.drop_column('bio_analysis_step', 'decision_json')

    op.drop_constraint('fk_bio_analysis_run_project_id', 'bio_analysis_run', type_='foreignkey')
    op.drop_index(op.f('ix_bio_analysis_run_project_id'), table_name='bio_analysis_run')
    op.drop_column('bio_analysis_run', 'rag_context_json')
    op.drop_column('bio_analysis_run', 'sop_profile_json')
    op.drop_column('bio_analysis_run', 'input_profile_json')
    op.drop_column('bio_analysis_run', 'input_type')
    op.drop_column('bio_analysis_run', 'input_cloud_file_ids_json')
    op.drop_column('bio_analysis_run', 'project_id')

    op.drop_constraint('fk_bio_agent_thread_project_id', 'bio_agent_thread', type_='foreignkey')
    op.drop_index(op.f('ix_bio_agent_thread_project_id'), table_name='bio_agent_thread')
    op.drop_column('bio_agent_thread', 'project_id')

    op.drop_index(op.f('ix_bio_agent_project_status'), table_name='bio_agent_project')
    op.drop_index(op.f('ix_bio_agent_project_user_id'), table_name='bio_agent_project')
    op.drop_index(op.f('ix_bio_agent_project_id'), table_name='bio_agent_project')
    op.drop_table('bio_agent_project')

