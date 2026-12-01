from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator


PROJECT_NO_PATTERN = r'^[A-Za-z0-9][A-Za-z0-9_-]{1,127}$'
REPORT_NO_PATTERN = r'^[A-Za-z0-9][A-Za-z0-9_-]{1,127}$'


class SingleCellQcJobCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')

    main_project_no: str = Field(pattern=PROJECT_NO_PATTERN)
    report_no: str = Field(pattern=REPORT_NO_PATTERN)
    report_title: str = Field(min_length=2, max_length=255)
    report_date: date = Field(default_factory=date.today)
    project_name: str = Field(min_length=1, max_length=255)
    client_org: str = Field(min_length=1, max_length=255)
    client_name: str = Field(min_length=1, max_length=128)
    species: str = Field(min_length=1, max_length=128)
    platform: str = Field(min_length=1, max_length=128)
    selected_samples: list[str] = Field(min_length=1, max_length=1000)
    remark: str | None = Field(default=None, max_length=4000)

    @field_validator('main_project_no', 'report_no', mode='before')
    @classmethod
    def strip_identifiers(cls, value: str) -> str:
        return str(value).strip()

    @field_validator('selected_samples')
    @classmethod
    def validate_selected_samples(cls, values: list[str]) -> list[str]:
        cleaned = [str(value).strip() for value in values]
        if any(not value or '/' in value or '\\' in value or value in {'.', '..'} for value in cleaned):
            raise ValueError('样本编号不合法')
        if len(cleaned) != len(set(cleaned)):
            raise ValueError('样本编号不能重复')
        return cleaned


class SingleCellQcSamplePublic(BaseModel):
    sample_id: str
    valid: bool
    pair_count: int
    lane_count: int
    total_size: int
    r1_read_lengths: list[int]
    r2_read_lengths: list[int]
    errors: list[str]


class SingleCellQcSamplesResponse(BaseModel):
    project_no: str
    sample_count: int
    valid_sample_count: int
    total_size: int
    samples: list[SingleCellQcSamplePublic]


class SingleCellQcSampleStatus(BaseModel):
    sample_id: str
    execution_order: int
    status: str
    error_message: str | None = None


class SingleCellQcDetail(BaseModel):
    report_no: str
    report_title: str
    main_project_no: str
    species: str
    platform: str
    stage: str
    current_sample: str | None = None
    completed_samples: int
    total_samples: int
    samples: list[SingleCellQcSampleStatus]
