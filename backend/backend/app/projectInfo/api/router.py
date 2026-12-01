from fastapi import APIRouter

from backend.app.projectInfo.api.v1.project_info import router as project_info_router
from backend.core.conf import settings

v1 = APIRouter(prefix=settings.FASTAPI_API_V1_PATH)
v1.include_router(project_info_router)
