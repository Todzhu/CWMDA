from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from backend.common.schema import SchemaBase

UnifiedTaskDomain = Literal['cloud_tool', 'sc_pipeline', 'report']
UnifiedTaskStatus = Literal[
    'pending',
    'queued',
    'running',
    'cancelling',
    'completed',
    'failed',
    'cancelled',
    'paused',
]
UnifiedTaskStatusGroup = Literal['all', 'active', 'completed', 'failed']


class UnifiedTaskItem(SchemaBase):
    """跨云工具、单细胞流程与报告生成的统一任务视图项"""

    task_key: str = Field(description='全局唯一任务标识（domain:id）')
    id: int = Field(description='所属业务域内的主键 ID')
    owner_id: int = Field(description='任务所属用户 ID')
    domain: UnifiedTaskDomain = Field(description='所属业务域')
    title: str = Field(description='任务标题')
    subtitle: str | None = Field(default=None, description='任务副标题 / 当前步骤说明')
    status: UnifiedTaskStatus = Field(description='归一化后的任务状态')
    raw_status: str = Field(description='原始业务状态')
    progress: int | None = Field(default=None, description='进度百分比（0-100），无精确进度时为 null')
    error_message: str | None = Field(default=None, description='失败或异常信息')
    created_at: datetime | None = Field(default=None, description='创建时间')
    updated_at: datetime | None = Field(default=None, description='最近更新时间')
    completed_at: datetime | None = Field(default=None, description='完成时间')
    meta: dict[str, Any] = Field(default_factory=dict, description='业务域扩展元数据')


class UnifiedTaskSummary(SchemaBase):
    """统一任务中心实时计数摘要"""

    total_count: int = Field(default=0, description='任务总数')
    active_count: int = Field(default=0, description='活跃任务数（排队+运行+取消中）')
    running_count: int = Field(default=0, description='运行中任务数（运行+取消中）')
    queued_count: int = Field(default=0, description='排队/等待任务数')
    completed_count: int = Field(default=0, description='已完成任务数')
    failed_count: int = Field(default=0, description='失败任务数')
    active_by_domain: dict[str, int] = Field(
        default_factory=lambda: {'cloud_tool': 0, 'sc_pipeline': 0, 'report': 0},
        description='各业务域活跃任务数',
    )
    total_by_domain: dict[str, int] = Field(
        default_factory=lambda: {'cloud_tool': 0, 'sc_pipeline': 0, 'report': 0},
        description='各业务域任务总数',
    )


class UnifiedTaskListResponse(SchemaBase):
    """统一任务分页列表响应"""

    items: list[UnifiedTaskItem] = Field(default_factory=list, description='当前页任务列表')
    total: int = Field(default=0, description='当前筛选条件下的任务总数')
    page: int = Field(default=1, description='当前页码')
    page_size: int = Field(default=20, description='每页条数')
    summary: UnifiedTaskSummary = Field(default_factory=UnifiedTaskSummary, description='全量任务摘要')
