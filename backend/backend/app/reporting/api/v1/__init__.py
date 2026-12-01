from fastapi import APIRouter

from backend.app.reporting.api.v1.reporting import router as reporting_router
from backend.app.reporting.api.v1.single_cell_qc import router as single_cell_qc_router

router = APIRouter(prefix='/sys/reporting', tags=['报表生成'])
router.include_router(reporting_router)
router.include_router(single_cell_qc_router)
