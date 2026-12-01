"""add bioclaw agent run

Revision ID: a1b2c3d4e5f6
Revises: c9f1e2a7d830
Create Date: 2026-05-29 10:00:00

"""
from alembic import op
import sqlalchemy as sa
import backend.common.model

revision = 'a1b2c3d4e5f6'
down_revision = 'c9f1e2a7d830'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'bioclaw_agent_run',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False, comment='主键 ID'),
        sa.Column('user_id', sa.BigInteger(), nullable=False, comment='关联用户 ID'),
        sa.Column('project_id', sa.BigInteger(), nullable=False, comment='关联 BioClaw 项目 ID'),
        sa.Column('thread_id', sa.BigInteger(), nullable=False, comment='关联对话线程 ID'),
        sa.Column(
            'status',
            sa.String(length=32),
            nullable=False,
            comment='状态: planning/waiting_confirmation/running/waiting_user_decision/completed/failed/cancelled',
        ),
        sa.Column('intent', sa.String(length=128), nullable=True, comment='用户意图'),
        sa.Column('current_node', sa.String(length=128), nullable=True, comment='当前 Agent 节点'),
        sa.Column('selected_pipeline_id', sa.BigInteger(), nullable=True, comment='关联 scPipeline ID'),
        sa.Column('plan_json', sa.JSON(), nullable=True, comment='结构化执行计划'),
        sa.Column('pending_decision_json', sa.JSON(), nullable=True, comment='待用户确认的决策'),
        sa.Column('last_error', backend.common.model.UniversalText(), nullable=True, comment='最近错误'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='创建时间'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='更新时间'),
        sa.PrimaryKeyConstraint('id'),
        comment='BioClaw Agent 执行状态表',
    )
    op.create_index(op.f('ix_bioclaw_agent_run_id'), 'bioclaw_agent_run', ['id'], unique=True)
    op.create_index(op.f('ix_bioclaw_agent_run_project_id'), 'bioclaw_agent_run', ['project_id'], unique=False)
    op.create_index(op.f('ix_bioclaw_agent_run_status'), 'bioclaw_agent_run', ['status'], unique=False)
    op.create_index(op.f('ix_bioclaw_agent_run_thread_id'), 'bioclaw_agent_run', ['thread_id'], unique=False)
    op.create_index(
        'ix_bioclaw_agent_run_thread_status',
        'bioclaw_agent_run',
        ['thread_id', 'status'],
        unique=False,
    )
    op.create_index(op.f('ix_bioclaw_agent_run_user_id'), 'bioclaw_agent_run', ['user_id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_bioclaw_agent_run_user_id'), table_name='bioclaw_agent_run')
    op.drop_index('ix_bioclaw_agent_run_thread_status', table_name='bioclaw_agent_run')
    op.drop_index(op.f('ix_bioclaw_agent_run_thread_id'), table_name='bioclaw_agent_run')
    op.drop_index(op.f('ix_bioclaw_agent_run_status'), table_name='bioclaw_agent_run')
    op.drop_index(op.f('ix_bioclaw_agent_run_project_id'), table_name='bioclaw_agent_run')
    op.drop_index(op.f('ix_bioclaw_agent_run_id'), table_name='bioclaw_agent_run')
    op.drop_table('bioclaw_agent_run')
