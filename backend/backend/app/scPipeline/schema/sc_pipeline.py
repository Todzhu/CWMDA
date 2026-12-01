from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class ScPipelineCreate(BaseModel):
    """创建 Pipeline 请求"""
    name: str = Field(..., min_length=2, max_length=200)
    description: str | None = None
    species: Literal['human', 'mouse'] = 'human'
    tissue: str | None = None
    project_id: str | None = None
    project_info: dict | None = None
    data_path: str | None = None
    is_multi_sample: bool = False


class ScPipelineUpdate(BaseModel):
    """更新 Pipeline 请求"""
    name: str | None = None
    description: str | None = None
    species: Literal['human', 'mouse'] | None = None
    data_path: str | None = None


class StepRunRequest(BaseModel):
    """执行步骤请求"""
    params: dict = Field(default_factory=dict)


class StepResponse(BaseModel):
    """步骤响应"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    step_index: int
    step_type: str
    status: str
    params: dict | None = None
    result_data: dict | None = None
    error_message: str | None = None
    task_id: str | None = None
    result_version: str | None = None
    queued_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None


class StepSummaryResponse(StepResponse):
    """列表用轻量步骤响应（排除大体积 tables、images 与 logs）"""

    @field_validator('result_data', mode='before')
    @classmethod
    def strip_heavy_result_data(cls, value: dict | None) -> dict | None:
        if not isinstance(value, dict):
            return None
        return {k: v for k, v in value.items() if k in {'stats', 'files', 'message'}}


class ScPipelineResponse(BaseModel):
    """Pipeline 响应"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None = None
    species: str
    data_path: str | None = None
    metadata_json: dict | None = None
    current_step: int
    status: str
    is_multi_sample: bool
    steps: list[StepResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ScPipelineListResponse(BaseModel):
    """Pipeline 列表响应（不含大体积步骤结果表与日志）"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None = None
    species: str
    data_path: str | None = None
    metadata_json: dict | None = None
    current_step: int
    status: str
    is_multi_sample: bool
    steps: list[StepSummaryResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
