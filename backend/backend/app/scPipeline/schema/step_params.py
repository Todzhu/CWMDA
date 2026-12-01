"""Validate submitted step parameters before changing any analysis results."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from backend.app.scPipeline.service.annotation import resolve_celltypist_model
from backend.app.scPipeline.service.common import ScPipelineRunnerError
from backend.app.scPipeline.service.steps.qc import ScanpyQCStepMixin


class StepParams(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False, strict=True)


class DataLoadParams(StepParams):
    # Sample rows include display labels and metadata maintained by the sample editor.
    samples: list[dict[str, Any]] = Field(default_factory=list)
    sample_groups: list[dict[str, Any]] = Field(default_factory=list)
    qc_gene_sets: list[dict[str, Any]] = Field(default_factory=list)
    mt_prefix: str = 'MT-'
    ribo_prefix: str = 'RPS,RPL'

    @field_validator('qc_gene_sets', mode='before')
    @classmethod
    def validate_gene_sets(cls, value):
        try:
            return ScanpyQCStepMixin._normalize_qc_gene_sets(value)
        except ScPipelineRunnerError as exc:
            raise ValueError(str(exc)) from exc


class CellFilterParams(StepParams):
    min_genes: int = Field(default=200, ge=0)
    min_cells: int = Field(default=10, ge=0)
    max_genes: int = Field(default=7000, gt=0)
    total_counts: int = Field(default=25000, gt=0)
    pct_counts_mt: float = Field(default=20, ge=0, le=100)
    pct_counts_ribo: float = Field(default=100, ge=0, le=100)
    doublet_rate: float = Field(default=5, gt=0, lt=100)
    doublet_score: float = Field(default=0.25, ge=0, le=1)
    auto_doublet_threshold: StrictBool = False
    gene_set_filters: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator('gene_set_filters', mode='before')
    @classmethod
    def validate_gene_set_filters(cls, value):
        try:
            return ScanpyQCStepMixin._normalize_gene_set_filters(value)
        except ScPipelineRunnerError as exc:
            raise ValueError(str(exc)) from exc

    @model_validator(mode='after')
    def check_gene_bounds(self):
        if self.min_genes > self.max_genes:
            raise ValueError('min_genes 不能超过 max_genes')
        return self


class ClusterParams(StepParams):
    cluster_method: Literal['leiden', 'louvain'] = 'leiden'
    resolution: float = Field(default=0.5, gt=0)
    n_hvg: int = Field(default=2000, ge=3)
    n_pcs: int = Field(default=20, ge=1)
    n_neighbors: int = Field(default=20, ge=2)
    batch_effect: Literal['none', 'bbknn', 'harmony'] = 'none'
    regress_out: StrictBool = False
    compute_tsne: StrictBool = True

    @field_validator('batch_effect', mode='before')
    @classmethod
    def normalize_batch_effect(cls, value):
        normalized = str(value).lower().replace('*', '').strip()
        return 'none' if normalized in {'no', 'none', 'false', '0'} else normalized


class ClusterSelectionParams(StepParams):
    cluster_key: str | None = None
    cluster_method: Literal['leiden', 'louvain'] | None = None
    resolution: float | None = Field(default=None, gt=0)


class MarkerParams(ClusterSelectionParams):
    method: Literal['wilcoxon', 't-test', 't-test_overestim_var'] = 'wilcoxon'
    logfc: float = Field(default=1, ge=0)
    fdr: float = Field(default=0.05, ge=0, le=1)
    pct: float = Field(default=0.25, ge=0, le=1)
    only_pos: StrictBool = True


class CellAnnotationParams(ClusterSelectionParams):
    annotation_action: Literal['auto_annotation', 'manual_revision', 'plot_marker_expression'] = 'auto_annotation'
    organism: Literal['human', 'mouse'] | None = None
    tissue: str = 'All'
    database: Literal['PanglaoDB', 'CellTypist'] = 'PanglaoDB'
    celltypist_model: str | None = None
    annotations: dict[str, str] = Field(default_factory=dict)
    marker_cell_types: list[str] | str = Field(default_factory=list)
    marker_cell_type_genes: list[dict[str, Any]] = Field(default_factory=list)
    gene_expression_genes: list[str] | str = Field(default_factory=list)

    @model_validator(mode='after')
    def check_annotation(self):
        if self.celltypist_model:
            resolve_celltypist_model(self.celltypist_model, self.organism)
        if self.annotation_action == 'manual_revision' and not self.annotations:
            raise ValueError('人工注释修订缺少 annotations 映射')
        return self


class ReportParams(StepParams):
    project_title: str = Field(min_length=1)
    project_id: str = ''
    customer_unit: str = Field(min_length=1)
    customer_name: str = Field(min_length=1)

    @field_validator('project_title', 'project_id', 'customer_unit', 'customer_name', mode='before')
    @classmethod
    def strip_report_text(cls, value):
        return value.strip() if isinstance(value, str) else value


PARAM_MODELS = {
    'data_load': DataLoadParams,
    'cell_filter': CellFilterParams,
    'cluster': ClusterParams,
    'marker_gene': MarkerParams,
    'cell_annotation': CellAnnotationParams,
    'report': ReportParams,
}

PARAM_ALIASES = {
    'cell_filter': {'upper_lim': 'max_genes', 'max_counts': 'total_counts', 'expected_doublet_rate': 'doublet_rate'},
    'cluster': {'n_top_genes': 'n_hvg', 'remove_batch': 'batch_effect'},
    'marker_gene': {
        'rank_genes_groups_method': 'method', 'rank_genes_groups_fc': 'logfc',
        'rank_genes_groups_fdr': 'fdr', 'rank_genes_groups_pct': 'pct',
    },
    'report': {'project_name': 'project_title', 'paddress': 'customer_unit', 'pcustmor': 'customer_name'},
}


def validate_step_params(step_type: str, params: dict[str, Any]) -> dict[str, Any]:
    """Return canonical submitted fields; omitted defaults stay omitted for pipeline inheritance."""
    model = PARAM_MODELS.get(step_type)
    if model is None:
        raise ValueError(f'未知步骤类型: {step_type}')
    canonical = dict(params)
    for alias, field in PARAM_ALIASES.get(step_type, {}).items():
        if alias in canonical:
            value = canonical.pop(alias)
            canonical.setdefault(field, value)
    return model.model_validate(canonical).model_dump(exclude_unset=True)
