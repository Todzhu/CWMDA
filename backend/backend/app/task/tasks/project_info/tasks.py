from celery import shared_task

from backend.app.projectInfo.service.lims_project_service import LimsProjectService
from backend.common.execution.locks import sync_redis_lock
from backend.database.sync_db import sync_db_session

LIMS_SYNC_LOCK_KEY = 'lims:project_info:sync:lock'


@shared_task(name='sync_project_info_cache', bind=True, max_retries=0)
def sync_project_info_cache(self) -> dict:
    """同步 LIMS 项目信息到本地缓存（与手动同步共享 Redis 分布式锁）"""
    with sync_redis_lock(LIMS_SYNC_LOCK_KEY, ttl_seconds=300) as acquired:
        if not acquired:
            return {'status': 'skipped', 'reason': 'sync_already_running', 'task_id': self.request.id}
        with sync_db_session() as db:
            result = LimsProjectService().sync_to_cache_sync(db)
    return {
        'status': result.get('status', 'success'),
        'total': result.get('total', 0),
        'synced': result.get('synced', 0),
        'task_id': self.request.id,
    }
