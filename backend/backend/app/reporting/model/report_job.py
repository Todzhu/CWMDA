from datetime import date, datetime

import sqlalchemy as sa

from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.common.model import Base, TimeZone, id_key


class ReportJob(Base):
    """????????"""

    __tablename__ = 'report_job'

    id: Mapped[id_key] = mapped_column(init=False)
    user_id: Mapped[int] = mapped_column(sa.Integer, index=True, comment='??ID')
    project_type: Mapped[str] = mapped_column(sa.String(64), index=True, comment='????')
    project_name: Mapped[str] = mapped_column(sa.String(255), comment='????')
    project_id: Mapped[str] = mapped_column(sa.String(128), comment='????')
    client_org: Mapped[str] = mapped_column(sa.String(255), comment='????')
    client_name: Mapped[str] = mapped_column(sa.String(128), comment='????')
    case_name: Mapped[str | None] = mapped_column(sa.String(128), default=None, comment='?????')
    n_case: Mapped[int | None] = mapped_column(sa.Integer, default=None, comment='??????')
    control_name: Mapped[str | None] = mapped_column(sa.String(128), default=None, comment='?????')
    n_control: Mapped[int | None] = mapped_column(sa.Integer, default=None, comment='??????')
    report_date: Mapped[date] = mapped_column(
        sa.Date,
        default_factory=date.today,
        server_default=sa.text('(CURRENT_DATE)'),
        comment='??????',
    )
    status: Mapped[str] = mapped_column(sa.String(32), default='pending', index=True, comment='????')
    output_dir: Mapped[str] = mapped_column(sa.String(1024), default='', comment='????')
    remark: Mapped[str | None] = mapped_column(sa.Text, default=None, comment='??')
    task_id: Mapped[str | None] = mapped_column(sa.String(128), default=None, comment='Celery??ID')
    report_html_path: Mapped[str | None] = mapped_column(sa.String(1024), default=None, comment='??HTML??')
    report_pdf_path: Mapped[str | None] = mapped_column(sa.String(1024), default=None, comment='??PDF??')
    error_message: Mapped[str | None] = mapped_column(sa.Text, default=None, comment='????')
    completed_at: Mapped[datetime | None] = mapped_column(TimeZone, default=None, comment='????')
    single_cell_qc: Mapped['SingleCellQcReport | None'] = relationship(
        'SingleCellQcReport',
        back_populates='report_job',
        cascade='all, delete-orphan',
        uselist=False,
        default=None,
    )


from backend.app.reporting.model.single_cell_qc import SingleCellQcReport
