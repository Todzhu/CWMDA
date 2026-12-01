from fastapi import APIRouter

from backend.app.cloudTools.api.v1.cloud_tool import router as cloud_tool_router
from backend.app.cloudTools.api.v1.execute import router as execute_router
from backend.app.cloudTools.api.v1.my_data import router as my_data_router
from backend.app.cloudTools.api.v1.message import router as message_router

router = APIRouter(prefix='/sys', tags=['云端工具'])

# 注意：execute_router 必须在 cloud_tool_router 之前，否则 /{pk} 会匹配到 /tasks
router.include_router(execute_router, prefix='/analysis-tools', tags=['分析任务'])
router.include_router(cloud_tool_router, prefix='/analysis-tools')
router.include_router(my_data_router, prefix='/my-data', tags=['我的数据'])
router.include_router(message_router, prefix='/messages', tags=['站内信'])
