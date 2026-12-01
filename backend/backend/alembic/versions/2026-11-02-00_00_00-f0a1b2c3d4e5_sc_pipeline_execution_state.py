"""Persist queued scPipeline submissions and their result versions.

Revision ID: f0a1b2c3d4e5
Revises: e9f1a2b3c4d5
"""

import sqlalchemy as sa
from alembic import op

revision = 'f0a1b2c3d4e5'
down_revision = 'e9f1a2b3c4d5'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('sc_pipeline_step', sa.Column('queued_at', sa.DateTime(), nullable=True))
    op.add_column('sc_pipeline_step', sa.Column('published_at', sa.DateTime(), nullable=True))
    op.add_column('sc_pipeline_step', sa.Column('worker_hostname', sa.String(255), nullable=True))
    op.add_column('sc_pipeline_step', sa.Column('result_version', sa.String(50), nullable=True))
    op.add_column('sc_pipeline_step', sa.Column('execution_context', sa.JSON(), nullable=True))
    op.create_index('ix_sc_pipeline_step_status_queued_at', 'sc_pipeline_step', ['status', 'queued_at'])
    op.execute("UPDATE sc_pipeline_step SET status = 'queued', queued_at = CURRENT_TIMESTAMP "
               "WHERE status = 'running' AND started_at IS NULL")


def downgrade() -> None:
    op.execute("UPDATE sc_pipeline_step SET status = 'running' WHERE status = 'queued'")
    op.drop_index('ix_sc_pipeline_step_status_queued_at', table_name='sc_pipeline_step')
    for column in ['execution_context', 'result_version', 'worker_hostname', 'published_at', 'queued_at']:
        op.drop_column('sc_pipeline_step', column)
