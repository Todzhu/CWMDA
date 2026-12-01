"""rename openclaw runtime columns

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-05-29 11:00:00

"""
from alembic import op
import sqlalchemy as sa

revision = 'b2c3d4e5f6a7'
down_revision = 'a1b2c3d4e5f6'
branch_labels = None
depends_on = None


def _has_column(table_name: str, column_name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if table_name not in inspector.get_table_names():
        return False
    return any(col['name'] == column_name for col in inspector.get_columns(table_name))


def upgrade():
    if _has_column('bioclaw_agent', 'openclaw_agent_id') and not _has_column('bioclaw_agent', 'runtime_agent_id'):
        op.alter_column(
            'bioclaw_agent',
            'openclaw_agent_id',
            new_column_name='runtime_agent_id',
            existing_type=sa.String(length=128),
            existing_nullable=True,
            comment='Agent Runtime 标识',
        )
    if _has_column('bioclaw_thread', 'openclaw_session_id') and not _has_column('bioclaw_thread', 'runtime_session_id'):
        op.alter_column(
            'bioclaw_thread',
            'openclaw_session_id',
            new_column_name='runtime_session_id',
            existing_type=sa.String(length=128),
            existing_nullable=True,
            comment='Agent Runtime 会话 ID',
        )


def downgrade():
    if _has_column('bioclaw_agent', 'runtime_agent_id') and not _has_column('bioclaw_agent', 'openclaw_agent_id'):
        op.alter_column(
            'bioclaw_agent',
            'runtime_agent_id',
            new_column_name='openclaw_agent_id',
            existing_type=sa.String(length=128),
            existing_nullable=True,
            comment='OpenClaw Agent 标识',
        )
    if _has_column('bioclaw_thread', 'runtime_session_id') and not _has_column('bioclaw_thread', 'openclaw_session_id'):
        op.alter_column(
            'bioclaw_thread',
            'runtime_session_id',
            new_column_name='openclaw_session_id',
            existing_type=sa.String(length=128),
            existing_nullable=True,
            comment='OpenClaw 会话 ID',
        )
