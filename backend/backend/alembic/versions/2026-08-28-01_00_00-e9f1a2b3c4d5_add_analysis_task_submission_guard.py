"""add analysis task submission guard

Revision ID: e9f1a2b3c4d5
Revises: d8e4f1a2b3c4
Create Date: 2026-08-28 01:00:00
"""

import sqlalchemy as sa

from alembic import op

revision = 'e9f1a2b3c4d5'
down_revision = 'd8e4f1a2b3c4'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'analysis_task',
        sa.Column('submission_fingerprint', sa.String(length=64), nullable=True, comment='任务提交指纹'),
    )
    op.create_index(
        'ix_analysis_task_submission_fingerprint',
        'analysis_task',
        ['submission_fingerprint'],
    )
    op.create_index(
        'ix_analysis_task_user_status_fingerprint',
        'analysis_task',
        ['user_id', 'status', 'submission_fingerprint'],
    )


def downgrade() -> None:
    op.drop_index('ix_analysis_task_user_status_fingerprint', table_name='analysis_task')
    op.drop_index('ix_analysis_task_submission_fingerprint', table_name='analysis_task')
    op.drop_column('analysis_task', 'submission_fingerprint')
