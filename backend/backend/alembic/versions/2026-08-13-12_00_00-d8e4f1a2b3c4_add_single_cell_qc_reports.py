"""add single-cell QC reports

Revision ID: d8e4f1a2b3c4
Revises: a7b8c9d0e1f2
Create Date: 2026-08-13 12:00:00
"""

import sqlalchemy as sa
from alembic import op

import backend.common.model


revision = 'd8e4f1a2b3c4'
down_revision = 'a7b8c9d0e1f2'
branch_labels = None
depends_on = None


def upgrade() -> None:
    for column in ('case_name', 'n_case', 'control_name', 'n_control'):
        existing_type = sa.Integer() if column in {'n_case', 'n_control'} else sa.String(length=128)
        op.alter_column('report_job', column, existing_type=existing_type, nullable=True)
    op.add_column(
        'report_job',
        sa.Column('report_pdf_path', sa.String(length=1024), nullable=True, comment='Report PDF path'),
    )

    op.create_table(
        'single_cell_qc_report',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('report_job_id', sa.BigInteger(), nullable=False, comment='Unified report job ID'),
        sa.Column('report_no', sa.String(length=64), nullable=False, comment='Report number'),
        sa.Column('main_project_no', sa.String(length=64), nullable=False, comment='Main project number'),
        sa.Column('report_title', sa.String(length=255), nullable=False, comment='Report title'),
        sa.Column('project_name', sa.String(length=255), nullable=False),
        sa.Column('client_org', sa.String(length=255), nullable=False),
        sa.Column('client_name', sa.String(length=128), nullable=False),
        sa.Column('species', sa.String(length=128), nullable=False),
        sa.Column('platform', sa.String(length=128), nullable=False),
        sa.Column('lims_snapshot', sa.JSON(), nullable=False),
        sa.Column('fastp_parameters', sa.JSON(), nullable=False),
        sa.Column('fastp_version', sa.String(length=200), nullable=True),
        sa.Column('rawdata_root_key', sa.String(length=64), nullable=False),
        sa.Column('project_path', sa.String(length=1024), nullable=False),
        sa.Column('selected_sample_count', sa.Integer(), nullable=False),
        sa.Column('total_input_size', sa.BigInteger(), nullable=False),
        sa.Column('stage', sa.String(length=32), nullable=False),
        sa.Column('current_sample', sa.String(length=255), nullable=True),
        sa.Column('completed_samples', sa.Integer(), nullable=False),
        sa.Column('total_samples', sa.Integer(), nullable=False),
        sa.Column('snapshot_at', backend.common.model.TimeZone(timezone=True), nullable=False),
        sa.Column('started_at', backend.common.model.TimeZone(timezone=True), nullable=True),
        sa.Column('completed_at', backend.common.model.TimeZone(timezone=True), nullable=True),
        sa.Column('template_version', sa.String(length=64), nullable=False),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['report_job_id'], ['report_job.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('report_job_id'),
        sa.UniqueConstraint('report_no'),
        comment='Single-cell FASTQ QC report configuration',
    )
    op.create_index('ix_single_cell_qc_report_main_project_no', 'single_cell_qc_report', ['main_project_no'])
    op.create_index('ix_single_cell_qc_report_report_no', 'single_cell_qc_report', ['report_no'], unique=True)
    op.create_index('ix_single_cell_qc_report_stage', 'single_cell_qc_report', ['stage'])

    op.create_table(
        'single_cell_qc_sample',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('report_id', sa.BigInteger(), nullable=False),
        sa.Column('sample_id', sa.String(length=255), nullable=False),
        sa.Column('execution_order', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('fastq_snapshot', sa.JSON(), nullable=False),
        sa.Column('input_size', sa.BigInteger(), nullable=False),
        sa.Column('pair_count', sa.Integer(), nullable=False),
        sa.Column('r1_read_lengths', sa.JSON(), nullable=False),
        sa.Column('r2_read_lengths', sa.JSON(), nullable=False),
        sa.Column('fastp_json_path', sa.String(length=1024), nullable=True),
        sa.Column('normalized_stats', sa.JSON(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('started_at', backend.common.model.TimeZone(timezone=True), nullable=True),
        sa.Column('completed_at', backend.common.model.TimeZone(timezone=True), nullable=True),
        sa.Column('created_time', backend.common.model.TimeZone(timezone=True), nullable=False),
        sa.Column('updated_time', backend.common.model.TimeZone(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['report_id'], ['single_cell_qc_report.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('report_id', 'execution_order', name='uq_single_cell_qc_sample_report_order'),
        sa.UniqueConstraint('report_id', 'sample_id', name='uq_single_cell_qc_sample_report_sample'),
        comment='Single-cell FASTQ QC selected sample',
    )
    op.create_index('ix_single_cell_qc_sample_report_status', 'single_cell_qc_sample', ['report_id', 'status'])


def downgrade() -> None:
    op.execute(
        "DELETE FROM report_job WHERE project_type = 'single_cell_qc'"
    )
    op.drop_index('ix_single_cell_qc_sample_report_status', table_name='single_cell_qc_sample')
    op.drop_table('single_cell_qc_sample')
    op.drop_index('ix_single_cell_qc_report_stage', table_name='single_cell_qc_report')
    op.drop_index('ix_single_cell_qc_report_report_no', table_name='single_cell_qc_report')
    op.drop_index('ix_single_cell_qc_report_main_project_no', table_name='single_cell_qc_report')
    op.drop_table('single_cell_qc_report')
    op.drop_column('report_job', 'report_pdf_path')
    for column in ('case_name', 'n_case', 'control_name', 'n_control'):
        existing_type = sa.Integer() if column in {'n_case', 'n_control'} else sa.String(length=128)
        op.alter_column('report_job', column, existing_type=existing_type, nullable=False)
