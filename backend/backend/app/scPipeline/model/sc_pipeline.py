from datetime import datetime

import sqlalchemy as sa

from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.common.model import Base, id_key


class ScPipeline(Base):
    """单细胞分析流程实例"""
    
    __tablename__ = 'sc_pipeline'
    
    id: Mapped[id_key] = mapped_column(init=False)
    user_id: Mapped[int] = mapped_column(sa.Integer, index=True, comment='用户ID')
    name: Mapped[str] = mapped_column(sa.String(200), comment='项目名称')
    description: Mapped[str | None] = mapped_column(sa.Text, default=None, comment='项目描述')
    species: Mapped[str] = mapped_column(sa.String(50), default='human', comment='物种')
    data_path: Mapped[str | None] = mapped_column(sa.String(500), default=None, comment='数据路径')
    current_step: Mapped[int] = mapped_column(sa.Integer, default=0, comment='当前步骤索引')
    status: Mapped[str] = mapped_column(
        sa.String(20), 
        default='created', 
        index=True,
        comment='状态: created|in_progress|running|paused|completed|error'
    )
    is_multi_sample: Mapped[bool] = mapped_column(sa.Boolean, default=False, comment='是否多样本分析')
    metadata_json: Mapped[dict | None] = mapped_column(sa.JSON, default=None, comment='额外元数据')
    created_at: Mapped[datetime] = mapped_column(sa.DateTime, default_factory=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime, 
        default_factory=datetime.now, 
        onupdate=datetime.now
    )
    
    # 关联步骤
    steps: Mapped[list["ScPipelineStep"]] = relationship(
        "ScPipelineStep",
        back_populates="pipeline",
        cascade="all, delete-orphan",
        default_factory=list,
    )


from backend.app.scPipeline.model.sc_pipeline_step import ScPipelineStep
