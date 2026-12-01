from time import sleep

from anyio import sleep as asleep

from backend.app.task.celery import celery_app

# 导入其他任务模块，使 Celery autodiscover 可以注册它们
from backend.app.task.tasks.r_script_runner import run_r_script  # noqa: F401
from backend.app.task.tasks.reporting import run_mock_report  # noqa: F401
from backend.app.task.tasks.single_cell_qc import run_single_cell_qc_report  # noqa: F401
from backend.app.task.tasks.sc_pipeline_runner import run_sc_pipeline_step  # noqa: F401
from backend.app.task.tasks.sc_pipeline_recovery import recover_sc_pipeline_steps  # noqa: F401


@celery_app.task(name='task_demo')
def task_demo() -> str:
    """示例任务，模拟耗时操作"""
    sleep(30)
    return 'test async'


@celery_app.task(name='task_demo_async')
async def task_demo_async() -> str:
    """异步示例任务，模拟耗时操作"""
    await asleep(30)
    return 'test async'


@celery_app.task(name='task_demo_params')
async def task_demo_params(hello: str, world: str | None = None) -> str:
    """参数示例任务，模拟传参操作"""
    await asleep(1)
    return hello + world
