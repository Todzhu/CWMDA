from datetime import datetime, timezone

import sqlalchemy as sa

from sqlalchemy.orm import Mapped, mapped_column

from backend.common.model import Base, MappedBase, id_key


class AnalysisSubmissionGuard(MappedBase):
    """Serializes admission to the shared analysis queue."""

    __tablename__ = 'analysis_submission_guard'
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)


sa.event.listen(
    AnalysisSubmissionGuard.__table__, 'after_create',
    sa.DDL('INSERT INTO analysis_submission_guard (id) VALUES (1)'),
)


def _utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AnalysisTask(Base):
    """分析任务表"""

    __tablename__ = 'analysis_task'

    id: Mapped[id_key] = mapped_column(init=False)
    user_id: Mapped[int] = mapped_column(sa.Integer, index=True, comment='用户ID')
    tool_id: Mapped[int] = mapped_column(sa.Integer, index=True, comment='工具ID')
    status: Mapped[str] = mapped_column(
        sa.String(32), default='pending', index=True, comment='状态: pending|running|cancelling|completed|failed|cancelled'
    )
    task_name: Mapped[str | None] = mapped_column(sa.String(128), default=None, comment='用户自定义任务名称')
    tool_name: Mapped[str | None] = mapped_column(sa.String(128), default=None, comment='工具名称（冗余存储）')
    progress: Mapped[int] = mapped_column(sa.Integer, default=0, comment='进度百分比 0-100')
    input_params: Mapped[dict | None] = mapped_column(sa.JSON, default=None, comment='输入参数')
    input_files: Mapped[dict | None] = mapped_column(sa.JSON, default=None, comment='输入文件映射')
    submission_fingerprint: Mapped[str | None] = mapped_column(
        sa.String(64),
        default=None,
        index=True,
        comment='任务提交指纹',
    )
    output_dir: Mapped[str | None] = mapped_column(sa.String(512), default=None, comment='输出目录')
    error_message: Mapped[str | None] = mapped_column(sa.Text, default=None, comment='错误信息')
    created_at: Mapped[datetime] = mapped_column(sa.DateTime, default_factory=_utc_now_naive, comment='创建时间')
    started_at: Mapped[datetime | None] = mapped_column(sa.DateTime, default=None, comment='开始时间')
    completed_at: Mapped[datetime | None] = mapped_column(sa.DateTime, default=None, comment='完成时间')
    celery_task_id: Mapped[str | None] = mapped_column(sa.String(255), default=None, comment='Celery任务ID')
