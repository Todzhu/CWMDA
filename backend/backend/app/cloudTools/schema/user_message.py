"""
用户站内信 Schema
"""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class UserMessageOut(BaseModel):
    """用户消息响应"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    content: str
    msg_type: str
    is_read: bool
    related_type: str | None = None
    related_id: int | None = None
    created_time: datetime


class UnreadCountOut(BaseModel):
    """未读消息数响应"""
    count: int
