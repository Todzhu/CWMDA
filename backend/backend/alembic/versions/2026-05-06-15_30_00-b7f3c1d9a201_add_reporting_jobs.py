"""add reporting jobs

Revision ID: b7f3c1d9a201
Revises: 1e0db4b4d482
Create Date: 2026-05-06 15:30:00

"""
from alembic import op
import sqlalchemy as sa
import backend.common.model

revision = 'b7f3c1d9a201'
down_revision = '1e0db4b4d482'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'report_job',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False, comment='?? ID'),
        sa.Column('user_id', sa.Integer(), nullable=False, comment='??ID'),
        sa.Column('project_type', sa.String(length=64), nullable=False, comment='????'),
        sa.Column('project_name', sa.String(length=255), nullable=False, comment='????'),
        sa.Column('project_id', sa.String(length=128), nullable=False, comment='????'),
        sa.Column('client_org', sa.String(length=255), nullable=False, comment='????'),
        sa.Column('client_name', sa.String(length=128), nullable=False, comment='????'),
        sa.Column('case_name', sa.String(length=128), nullable=False, comment='?????'),
        sa.Column('n_case', sa.Integer(), nullable=False, comment='??????'),
        sa.Column('control_name', sa.String(length=128), nullable=False, comment='?????'),
        sa.Column('n_control', sa.Integer(), nullable=False, comment='??????'),
        sa.Column('status', sa.String(length=32), nullable=False, comment='????'),
        sa.Column('output_dir', sa.String(length=1024), nullable=False, comment='????'),
        sa.Column('remark', sa.Text(), nullable=True, comment='??'),
        sa.Column('task_id', sa.String(length=128), nullable=True, comment='Celery??ID'),
        sa.Column('report_html_path', sa.String(length=1024), nullable=True, comment='??HTML??'),
        sa.Column('error_message', sa.Text(), nullable=True, comment='????'),
        sa.Column('completed_at', backend.common.model.TimeZone(timezone=True), nullable=True, comment='????'),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False, comment='????'),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True, comment='????'),
        sa.PrimaryKeyConstraint('id'),
        comment='????????',
    )
    op.create_index(op.f('ix_report_job_id'), 'report_job', ['id'], unique=True)
    op.create_index(op.f('ix_report_job_project_type'), 'report_job', ['project_type'], unique=False)
    op.create_index(op.f('ix_report_job_status'), 'report_job', ['status'], unique=False)
    op.create_index(op.f('ix_report_job_user_id'), 'report_job', ['user_id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_report_job_user_id'), table_name='report_job')
    op.drop_index(op.f('ix_report_job_status'), table_name='report_job')
    op.drop_index(op.f('ix_report_job_project_type'), table_name='report_job')
    op.drop_index(op.f('ix_report_job_id'), table_name='report_job')
    op.drop_table('report_job')
