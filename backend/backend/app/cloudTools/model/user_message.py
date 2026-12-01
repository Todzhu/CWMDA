from datetime import datetime

import sqlalchemy as sa

from sqlalchemy.orm import Mapped, mapped_column

from backend.common.model import Base, id_key


class UserMessage(Base):
    """用户站内信表"""

    __tablename__ = 'cloud_user_message'

    id: Mapped[id_key] = mapped_column(init=False)
    user_id: Mapped[int] = mapped_column(sa.Integer, kw_only=True, index=True, comment='用户ID')
    title: Mapped[str] = mapped_column(sa.String(128), kw_only=True, comment='消息标题')
    content: Mapped[str] = mapped_column(sa.String(512), kw_only=True, comment='消息内容')
    msg_type: Mapped[str] = mapped_column(
        sa.String(32), 
        kw_only=True,
        default='task_completed', 
        comment='消息类型: task_completed|task_failed'
    )
    is_read: Mapped[bool] = mapped_column(sa.Boolean, default=False, comment='是否已读')
    related_type: Mapped[str | None] = mapped_column(sa.String(24), default=None)
    related_id: Mapped[int | None] = mapped_column(
        sa.Integer, 
        default=None, 
        index=True, 
        comment='关联ID，如任务ID'
    )

