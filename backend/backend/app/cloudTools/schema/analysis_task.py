"""
分析任务 Schema
"""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ExecuteToolRequest(BaseModel):
    """执行工具请求"""
    task_name: str | None = Field(None, max_length=128, description='自定义任务名称')
    files: dict[str, int | None] = Field(default_factory=dict, description='文件映射 {key: file_id}')
    file_contents: dict[str, str] = Field(default_factory=dict, description='文件内容 {key: csv_content}')
    file_urls: dict[str, str] = Field(default_factory=dict, description='文件URL {key: url}，用于示例数据等')
    params: dict = Field(default_factory=dict, description='参数配置')


class TaskStatusResponse(BaseModel):
    """任务状态响应"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str = Field(description='pending|running|cancelling|completed|failed|cancelled')
    task_name: str | None = None
    tool_name: str | None = None
    tool_id: int
    progress: int = 0
    output_dir: str | None = None
    error_message: str | None = None
    input_params: dict | None = None
    input_files: dict | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None


class ExecuteToolResponse(BaseModel):
    """执行工具响应"""
    task_id: int
    status: str
    message: str
    is_long_running: bool = False


class TaskListResponse(BaseModel):
    """任务列表响应"""
    items: list[TaskStatusResponse]
    total: int
    page: int
    page_size: int


class SaveTaskFilesToMyDataRequest(BaseModel):
    """保存分析结果到我的数据请求"""

    file_names: list[str] | None = Field(default=None, description='要保存的相对文件路径列表，空则保存全部结果文件')
    folder_name: str | None = Field(default=None, max_length=128, description='目标文件夹名称')
    parent_id: int | None = Field(default=None, description='目标父文件夹 ID')
