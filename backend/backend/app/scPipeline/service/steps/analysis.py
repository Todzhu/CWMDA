from __future__ import annotations

from backend.app.scPipeline.service.steps.artifact import ScanpyArtifactMixin
from backend.app.scPipeline.service.steps.cell_annotation import ScanpyCellAnnotationStepMixin
from backend.app.scPipeline.service.steps.cluster import ScanpyClusterStepMixin
from backend.app.scPipeline.service.steps.data_load import ScanpyDataLoadStepMixin
from backend.app.scPipeline.service.steps.marker import ScanpyMarkerStepMixin
from backend.app.scPipeline.service.steps.qc import ScanpyQCStepMixin


class ScanpyAnalysisStepsMixin(
    ScanpyDataLoadStepMixin,
    ScanpyQCStepMixin,
    ScanpyClusterStepMixin,
    ScanpyMarkerStepMixin,
    ScanpyCellAnnotationStepMixin,
    ScanpyArtifactMixin,
):
    pass
