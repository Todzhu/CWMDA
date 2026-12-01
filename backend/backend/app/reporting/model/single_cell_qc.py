from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.common.model import Base, TimeZone, id_key


class SingleCellQcReport(Base, kw_only=True):
    """Project-level single-cell FASTQ QC report configuration."""

    __tablename__ = 'single_cell_qc_report'
    __table_args__ = (
        sa.Index('ix_single_cell_qc_report_stage', 'stage'),
        {'comment': 'Single-cell FASTQ QC report configuration'},
    )

    id: Mapped[id_key] = mapped_column(init=False)
    report_job_id: Mapped[int] = mapped_column(
        sa.BigInteger,
        sa.ForeignKey('report_job.id', ondelete='CASCADE'),
        unique=True,
        comment='Unified report job ID',
    )
    report_no: Mapped[str] = mapped_column(sa.String(64), unique=True, index=True, comment='Report number')
    main_project_no: Mapped[str] = mapped_column(sa.String(64), index=True, comment='Main project number')
    report_title: Mapped[str] = mapped_column(sa.String(255), comment='Report title')
    project_name: Mapped[str] = mapped_column(sa.String(255), comment='Confirmed project name')
    client_org: Mapped[str] = mapped_column(sa.String(255), comment='Confirmed client organization')
    client_name: Mapped[str] = mapped_column(sa.String(128), comment='Confirmed contact')
    species: Mapped[str] = mapped_column(sa.String(128), comment='Confirmed species')
    platform: Mapped[str] = mapped_column(sa.String(128), comment='Confirmed sequencing platform')
    lims_snapshot: Mapped[dict] = mapped_column(sa.JSON, default_factory=dict, comment='Merged LIMS snapshot')
    fastp_parameters: Mapped[dict] = mapped_column(sa.JSON, default_factory=dict, comment='fastp parameter snapshot')
    fastp_version: Mapped[str | None] = mapped_column(sa.String(200), default=None, comment='fastp version')
    rawdata_root_key: Mapped[str] = mapped_column(sa.String(64), default='single_cell_rawdata', comment='Raw data root key')
    project_path: Mapped[str] = mapped_column(sa.String(1024), comment='Internal resolved project path')
    selected_sample_count: Mapped[int] = mapped_column(sa.Integer, comment='Selected sample count')
    total_input_size: Mapped[int] = mapped_column(sa.BigInteger, comment='Total FASTQ bytes')
    stage: Mapped[str] = mapped_column(sa.String(32), default='pending', comment='Current pipeline stage')
    current_sample: Mapped[str | None] = mapped_column(sa.String(255), default=None, comment='Current sample ID')
    completed_samples: Mapped[int] = mapped_column(sa.Integer, default=0, comment='Completed sample count')
    total_samples: Mapped[int] = mapped_column(sa.Integer, comment='Total sample count')
    snapshot_at: Mapped[datetime] = mapped_column(TimeZone, comment='Input snapshot time')
    started_at: Mapped[datetime | None] = mapped_column(TimeZone, default=None, comment='Start time')
    completed_at: Mapped[datetime | None] = mapped_column(TimeZone, default=None, comment='Completion time')
    template_version: Mapped[str] = mapped_column(sa.String(64), comment='Report template version')

    report_job: Mapped['ReportJob | None'] = relationship('ReportJob', back_populates='single_cell_qc', default=None)
    samples: Mapped[list['SingleCellQcSample']] = relationship(
        'SingleCellQcSample',
        back_populates='report',
        cascade='all, delete-orphan',
        order_by='SingleCellQcSample.execution_order',
        default_factory=list,
    )


class SingleCellQcSample(Base, kw_only=True):
    """Selected sample and immutable FASTQ snapshot for single-cell QC."""

    __tablename__ = 'single_cell_qc_sample'
    __table_args__ = (
        sa.UniqueConstraint('report_id', 'sample_id', name='uq_single_cell_qc_sample_report_sample'),
        sa.UniqueConstraint('report_id', 'execution_order', name='uq_single_cell_qc_sample_report_order'),
        sa.Index('ix_single_cell_qc_sample_report_status', 'report_id', 'status'),
        {'comment': 'Single-cell FASTQ QC selected sample'},
    )

    id: Mapped[id_key] = mapped_column(init=False)
    report_id: Mapped[int] = mapped_column(
        sa.BigInteger,
        sa.ForeignKey('single_cell_qc_report.id', ondelete='CASCADE'),
        comment='Single-cell QC report ID',
    )
    sample_id: Mapped[str] = mapped_column(sa.String(255), comment='Sample folder name')
    execution_order: Mapped[int] = mapped_column(sa.Integer, comment='Stable execution order')
    status: Mapped[str] = mapped_column(sa.String(20), default='pending', comment='pending/running/completed/failed')
    fastq_snapshot: Mapped[dict] = mapped_column(sa.JSON, comment='Internal paired FASTQ snapshot')
    input_size: Mapped[int] = mapped_column(sa.BigInteger, comment='Input FASTQ bytes')
    pair_count: Mapped[int] = mapped_column(sa.Integer, comment='Paired FASTQ count')
    r1_read_lengths: Mapped[list] = mapped_column(sa.JSON, default_factory=list, comment='Detected R1 lengths')
    r2_read_lengths: Mapped[list] = mapped_column(sa.JSON, default_factory=list, comment='Detected R2 lengths')
    fastp_json_path: Mapped[str | None] = mapped_column(sa.String(1024), default=None, comment='Internal fastp JSON path')
    normalized_stats: Mapped[dict | None] = mapped_column(sa.JSON, default=None, comment='Normalized fastp statistics')
    error_message: Mapped[str | None] = mapped_column(sa.Text, default=None, comment='User-safe error summary')
    started_at: Mapped[datetime | None] = mapped_column(TimeZone, default=None, comment='Start time')
    completed_at: Mapped[datetime | None] = mapped_column(TimeZone, default=None, comment='Completion time')

    report: Mapped[SingleCellQcReport | None] = relationship(
        'SingleCellQcReport', back_populates='samples', default=None
    )


from backend.app.reporting.model.report_job import ReportJob
