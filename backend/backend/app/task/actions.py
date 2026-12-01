from starlette.concurrency import run_in_threadpool

from backend.app.task.celery import celery_app
from backend.common.socketio.server import sio


@sio.event
async def task_worker_status(sid, data) -> None:  # noqa: ANN001
    """任务 Worker 状态事件"""
    session = await sio.get_session(sid)
    if not session.get('is_superuser'):
        await sio.emit('task_worker_status', {'error': 'Forbidden'}, to=sid)
        return
    worker = await run_in_threadpool(celery_app.control.ping)
    await sio.emit('task_worker_status', worker, to=sid)
