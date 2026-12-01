from fastapi import APIRouter

from backend.app.admin.api.router import v1 as admin_v1
from backend.app.cloudTools.api.router import v1 as cloud_tools_v1
from backend.app.task.api.router import v1 as task_v1
from backend.app.scPipeline.api.router import v1 as sc_pipeline_v1
from backend.app.reporting.api.router import v1 as reporting_v1
from backend.app.projectInfo.api.router import v1 as project_info_v1
from backend.app.singlecellLab.api.router import router as singlecell_lab_router

router = APIRouter()

router.include_router(admin_v1)
router.include_router(task_v1)
router.include_router(cloud_tools_v1)
router.include_router(sc_pipeline_v1)
router.include_router(reporting_v1)
router.include_router(project_info_v1)
router.include_router(singlecell_lab_router)
