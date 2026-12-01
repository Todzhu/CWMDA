from typing import Literal

from pydantic import Field

from backend.common.schema import SchemaBase


class PlatformStatusSummary(SchemaBase):
    """平台运行状态摘要"""

    level: Literal['normal', 'busy', 'high'] = Field(description='负载等级')
    cpu_percent: float = Field(description='CPU 使用率（%）')
    memory_percent: float = Field(description='内存使用率（%）')
    running_tasks: int = Field(description='运行中任务数')
    pending_tasks: int = Field(description='等待中任务数')
    message: str = Field(description='状态提示')
