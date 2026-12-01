from pydantic import BaseModel, Field


class ProjectInfoItem(BaseModel):
    id: int
    progress_id: str | None = None
    callback_url: str | None = None
    project_no: str | None = None
    project_name: str | None = None
    link_type: str | None = None
    project_contact_name: str | None = None
    project_contact_mail: str | None = None
    project_contact_phone: str | None = None
    project_manager_name: str | None = None
    project_manager_mail: str | None = None
    project_manager_phone: str | None = None
    experiment_handler_name: str | None = None
    experiment_handler_mail: str | None = None
    experiment_handler_phone: str | None = None
    project_id: int | None = None
    saler_name: str | None = None
    saler_mail: str | None = None
    saler_phone: str | None = None
    customer_company: str | None = None
    db_address: str | None = None
    report_auditor_mail: str | None = None
    report_auditor_name: str | None = None
    report_audit_phone: str | None = None
    species_abb: str | None = None
    species_eng_abb: str | None = None
    second_level_code: str | None = None
    contract_no: str | None = None
    single_cell_again_flag: int | None = None
    synced_at: str | None = None


class ProjectInfoListResponse(BaseModel):
    items: list[ProjectInfoItem]
    page: int = Field(ge=1)
    size: int = Field(ge=1)
    total: int = Field(ge=0)
    total_pages: int = Field(ge=0)
    links: dict[str, str | None] = Field(default_factory=dict)


class ProjectInfoSyncResponse(BaseModel):
    total: int = Field(ge=0)
    synced: int = Field(ge=0)
    status: str


class ProjectInfoSecondLevelCodesResponse(BaseModel):
    items: list[str] = Field(default_factory=list)


class ProjectInfoResolveResponse(BaseModel):
    match_type: str
    items: list[ProjectInfoItem] = Field(default_factory=list)


class ProjectInfoMergedField(BaseModel):
    value: str | None = None
    candidates: list[str] = Field(default_factory=list)
    conflicted: bool = False


class ProjectInfoMainProjectResponse(BaseModel):
    main_project_no: str
    matched_count: int = Field(ge=0)
    fields: dict[str, ProjectInfoMergedField] = Field(default_factory=dict)


class ProjectInfoSyncStatus(BaseModel):
    cached_total: int = Field(ge=0)
    last_sync_status: str | None = None
    last_sync_total: int | None = None
    last_sync_synced: int | None = None
    last_sync_error: str | None = None
    last_sync_started_at: str | None = None
    last_sync_finished_at: str | None = None
