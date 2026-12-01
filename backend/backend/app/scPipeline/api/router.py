from fastapi import APIRouter

from backend.app.scPipeline.api.v1.sc_pipeline import router as sc_pipeline_router
from backend.core.conf import settings

v1 = APIRouter(prefix=settings.FASTAPI_API_V1_PATH)
v1.include_router(sc_pipeline_router)
