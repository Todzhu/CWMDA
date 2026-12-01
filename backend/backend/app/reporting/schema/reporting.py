from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.reporting.schema.single_cell_qc import SingleCellQcDetail


class ReportJobCreate(BaseModel):
    project_type: Literal['proteomics', 'ptm', 'metabolism', 'rnaseq'] = 'proteomics'
    project_name: str = Field(..., min_length=2, max_length=255)
    project_id: str = Field(..., min_length=2, max_length=128)
    report_date: date = Field(default_factory=date.today)
    client_org: str = Field(..., min_length=2, max_length=255)
    client_name: str = Field(..., min_length=1, max_length=128)
    remark: str | None = None
    case_name: str = Field(..., min_length=1, max_length=128)
    n_case: int = Field(..., gt=0)
    control_name: str = Field(..., min_length=1, max_length=128)
    n_control: int = Field(..., gt=0)

    @field_validator('project_id', 'case_name', 'control_name')
    @classmethod
    def validate_safe_identifiers(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError('字段不能为空')
        if cleaned.startswith('-') or '/' in cleaned or '\\' in cleaned or '..' in cleaned:
            raise ValueError('不能以 - 开头或包含路径分隔符 / ..')
        if '<' in cleaned or '>' in cleaned or any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
            raise ValueError('包含非法字符或控制字符')
        return cleaned

    @field_validator('project_name', 'client_org', 'client_name')
    @classmethod
    def validate_safe_display_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError('字段不能为空')
        if cleaned.startswith('-'):
            raise ValueError('不能以 - 开头')
        if '<' in cleaned or '>' in cleaned or any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
            raise ValueError('包含非法字符或控制字符')
        return cleaned


class ReportJobListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_type: str
    project_name: str
    project_id: str
    report_date: date | None = None
    client_org: str
    client_name: str
    remark: str | None = None
    case_name: str | None
    n_case: int | None
    control_name: str | None
    n_control: int | None
    status: str
    output_dir: str
    report_html_path: str | None = None
    pdf_ready: bool = False
    error_message: str | None = None
    task_id: str | None = None
    created_time: datetime
    updated_time: datetime | None = None
    completed_at: datetime | None = None
    report_url: str | None = None
    single_cell_sample_count: int | None = None


class ReportJobDetail(ReportJobListItem):
    user_id: int
    single_cell_qc: SingleCellQcDetail | None = None


class ReportJobListResponse(BaseModel):
    items: list[ReportJobListItem]
    total: int
    page: int
    page_size: int
