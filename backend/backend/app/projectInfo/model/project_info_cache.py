from datetime import datetime

import sqlalchemy as sa

from sqlalchemy.orm import Mapped, mapped_column

from backend.common.model import MappedBase


class ProjectLimsInfoCache(MappedBase):
    """LIMS 项目信息本地缓存"""

    __tablename__ = 'project_lims_info_cache'

    id: Mapped[int] = mapped_column(sa.BigInteger, primary_key=True, comment='LIMS 主键 ID')
    progress_id: Mapped[str | None] = mapped_column(sa.String(64), default=None)
    callback_url: Mapped[str | None] = mapped_column(sa.String(255), default=None)
    project_no: Mapped[str | None] = mapped_column(sa.String(64), index=True, default=None)
    project_name: Mapped[str | None] = mapped_column(sa.String(255), index=True, default=None)
    link_type: Mapped[str | None] = mapped_column(sa.String(64), index=True, default=None)
    project_contact_name: Mapped[str | None] = mapped_column(sa.String(64), default=None)
    project_contact_mail: Mapped[str | None] = mapped_column(sa.String(64), default=None)
    project_contact_phone: Mapped[str | None] = mapped_column(sa.String(50), default=None)
    project_manager_name: Mapped[str | None] = mapped_column(sa.String(64), default=None)
    project_manager_mail: Mapped[str | None] = mapped_column(sa.String(64), default=None)
    project_manager_phone: Mapped[str | None] = mapped_column(sa.String(50), default=None)
    experiment_handler_name: Mapped[str | None] = mapped_column(sa.String(64), default=None)
    experiment_handler_mail: Mapped[str | None] = mapped_column(sa.String(64), default=None)
    experiment_handler_phone: Mapped[str | None] = mapped_column(sa.String(255), default=None)
    project_id: Mapped[int | None] = mapped_column(sa.BigInteger, default=None)
    saler_name: Mapped[str | None] = mapped_column(sa.String(64), default=None)
    saler_mail: Mapped[str | None] = mapped_column(sa.String(64), default=None)
    saler_phone: Mapped[str | None] = mapped_column(sa.String(64), default=None)
    customer_company: Mapped[str | None] = mapped_column(sa.String(255), index=True, default=None)
    db_address: Mapped[str | None] = mapped_column(sa.String(255), default=None)
    report_auditor_mail: Mapped[str | None] = mapped_column(sa.String(255), default=None)
    report_auditor_name: Mapped[str | None] = mapped_column(sa.String(255), default=None)
    report_audit_phone: Mapped[str | None] = mapped_column(sa.String(255), default=None)
    species_abb: Mapped[str | None] = mapped_column(sa.String(255), index=True, default=None)
    species_eng_abb: Mapped[str | None] = mapped_column(sa.String(255), default=None)
    second_level_code: Mapped[str | None] = mapped_column(sa.String(64), index=True, default=None)
    contract_no: Mapped[str | None] = mapped_column(sa.String(64), default=None)
    single_cell_again_flag: Mapped[int | None] = mapped_column(
        sa.SmallInteger,
        default=None,
        comment='单细胞是否允许重新分析：1允许，0不允许',
    )
    synced_at: Mapped[datetime] = mapped_column(sa.DateTime, comment='同步时间')


class ProjectLimsSyncLog(MappedBase):
    """LIMS 项目信息同步日志"""

    __tablename__ = 'project_lims_sync_log'

    id: Mapped[int] = mapped_column(sa.BigInteger, primary_key=True, autoincrement=True)
    status: Mapped[str] = mapped_column(sa.String(20), comment='同步状态')
    total: Mapped[int] = mapped_column(sa.Integer, default=0, comment='远程总数')
    synced: Mapped[int] = mapped_column(sa.Integer, default=0, comment='同步数量')
    error_message: Mapped[str | None] = mapped_column(sa.Text, default=None, comment='错误信息')
    started_at: Mapped[datetime] = mapped_column(sa.DateTime, index=True, comment='开始时间')
    finished_at: Mapped[datetime | None] = mapped_column(sa.DateTime, default=None, comment='结束时间')
