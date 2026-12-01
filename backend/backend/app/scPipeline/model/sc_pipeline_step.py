from datetime import datetime

import sqlalchemy as sa

from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.common.model import Base, id_key


class ScPipelineStep(Base):
    """单细胞分析流程步骤执行记录"""

    __tablename__ = 'sc_pipeline_step'
    __table_args__ = (
        sa.Index('ix_sc_pipeline_step_pipeline_step_index', 'pipeline_id', 'step_index'),
        sa.Index('ix_sc_pipeline_step_status_queued_at', 'status', 'queued_at'),
        {'comment': '单细胞分析流程步骤执行记录'},
    )

    id: Mapped[id_key] = mapped_column(init=False)
    pipeline_id: Mapped[int] = mapped_column(sa.BigInteger, sa.ForeignKey('sc_pipeline.id', ondelete='CASCADE'), index=True)
    step_index: Mapped[int] = mapped_column(sa.Integer, comment='步骤索引')
    step_type: Mapped[str] = mapped_column(sa.String(50), comment='步骤类型')
    status: Mapped[str] = mapped_column(
        sa.String(20),
        default='pending',
        comment='状态: pending|queued|running|completed|error|skipped'
    )
    params: Mapped[dict | None] = mapped_column(sa.JSON, default=None, comment='执行参数')
    result_path: Mapped[str | None] = mapped_column(sa.String(500), default=None, comment='结果文件路径')
    result_data: Mapped[dict | None] = mapped_column(sa.JSON, default=None, comment='结果数据/可视化配置')
    error_message: Mapped[str | None] = mapped_column(sa.Text, default=None, comment='错误信息')
    task_id: Mapped[str | None] = mapped_column(sa.String(50), default=None, comment='Celery 任务ID')
    queued_at: Mapped[datetime | None] = mapped_column(sa.DateTime, default=None)
    published_at: Mapped[datetime | None] = mapped_column(sa.DateTime, default=None)
    worker_hostname: Mapped[str | None] = mapped_column(sa.String(255), default=None)
    result_version: Mapped[str | None] = mapped_column(sa.String(50), default=None, comment='当前成功结果版本')
    execution_context: Mapped[dict | None] = mapped_column(sa.JSON, default=None, comment='本次辅助操作的原步骤状态')
    started_at: Mapped[datetime | None] = mapped_column(sa.DateTime, default=None)
    completed_at: Mapped[datetime | None] = mapped_column(sa.DateTime, default=None)

    # 关联 Pipeline
    pipeline: Mapped["ScPipeline"] = relationship(
        "ScPipeline",
        back_populates="steps",
        default=None,
    )


from backend.app.scPipeline.model.sc_pipeline import ScPipeline
