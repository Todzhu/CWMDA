"""add report job report date

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-06-10 10:00:00

"""
from alembic import op
import sqlalchemy as sa

revision = 'a7b8c9d0e1f2'
down_revision = 'f6a7b8c9d0e1'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    columns = {column['name'] for column in inspector.get_columns('report_job')}
    if 'report_date' not in columns:
        op.add_column(
            'report_job',
            sa.Column(
                'report_date',
                sa.Date(),
                nullable=True,
                server_default=sa.text('(CURRENT_DATE)'),
                comment='生成报告日期',
            ),
        )
    op.execute('UPDATE report_job SET report_date = DATE(created_time) WHERE report_date IS NULL')
    op.alter_column(
        'report_job',
        'report_date',
        existing_type=sa.Date(),
        nullable=False,
        server_default=sa.text('(CURRENT_DATE)'),
    )


def downgrade():
    op.drop_column('report_job', 'report_date')
