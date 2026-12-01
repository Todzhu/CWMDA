"""
R 脚本执行 Celery 任务

用于异步执行分析工具配置的 R 脚本

重要说明：
    本模块使用同步数据库会话而非异步会话，原因是：
    1. Celery Worker 中使用 asyncio.run() 每次会创建新的事件循环
    2. 全局的 async_db_session 连接池会绑定到首次使用的事件循环
    3. 第二次任务执行时，新的事件循环与旧连接池冲突，导致 
       "Future attached to a different loop" 错误
    4. 使用同步数据库操作彻底避免此问题
"""
import os
import hashlib
import json
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from contextlib import contextmanager
from typing import Generator

from celery import shared_task
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.path_conf import TOOLS_DIR
from backend.common.execution import process_control
from backend.common.execution.env import (
    SECRET_ENV_PREFIXES as _SECRET_ENV_PREFIXES,
    SECRET_ENV_SUBSTRINGS as _SECRET_ENV_SUBSTRINGS,
    sanitized_subprocess_env,
)
from backend.common.execution.locks import execution_lock
from backend.common.socketio.actions import emit_task_notification_sync
from backend.core.conf import settings
from backend.database.sync_db import (
    create_sync_database_url as _create_sync_database_url,
    get_sync_session_factory as _get_sync_session_factory,
    sync_db_session,
)
from backend.app.cloudTools.service.tool_arguments import validate_tool_arguments
from backend.app.cloudTools.service.result_manifest import collect_result_manifest
from backend.app.cloudTools.service.analysis_task_service import (
    _utc_now_naive,
    claim_pending_analysis_task,
    finish_cancelled_analysis_task,
    finish_running_analysis_task,
)


def _sanitized_subprocess_env() -> dict[str, str]:
    return sanitized_subprocess_env(single_thread=True)


_DISALLOWED_DOCKER_OPTION_FLAGS = (
    '--privileged',
    '--cap-add',
    '--security-opt',
    '--pid',
    '--ipc',
    '--uts',
    '--net',
    '--network',
    '--device',
    '-v',
    '--volume',
    '--mount',
    '--userns',
    '--cgroupns',
)


def _validate_docker_options(options: list[str]) -> list[str]:
    for option in options:
        normalized = option.strip()
        flag = normalized.split('=', 1)[0]
        if flag in _DISALLOWED_DOCKER_OPTION_FLAGS:
            raise ValueError(f'不允许使用高危 Docker 参数: {flag}')
    return options


def _as_list(value) -> list:
    if not value:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        return [item.strip() for item in value.splitlines() if item.strip()]
    return list(value)


def _dedupe(items: list[str]) -> list[str]:
    result = []
    seen = set()
    for item in items:
        if item and item not in seen:
            result.append(item)
            seen.add(item)
    return result


def _same_path_mount(path: str, *, read_only: bool = False) -> str:
    return f'{path}:{path}:ro' if read_only else f'{path}:{path}'


def _build_auto_docker_mounts(
    *,
    script_path: str,
    output_dir: str,
    input_files: dict,
    image_path: str | None = None,
) -> list[str]:
    resolved_output = Path(output_dir).resolve()
    mounts: list[str] = []
    if image_path:
        mounts.append(_same_path_mount(str(Path(image_path).resolve()), read_only=True))
    mounts.append(_same_path_mount(str(Path(script_path).resolve().parent), read_only=True))
    mounts.append(_same_path_mount(str(resolved_output), read_only=False))
    for file_path in input_files.values():
        resolved_input = Path(file_path).resolve()
        try:
            resolved_input.relative_to(resolved_output)
        except ValueError:
            # Mount ONLY the specific input file/dir read-only; never expose sibling/parent user dirs.
            mounts.append(_same_path_mount(str(resolved_input), read_only=True))
    return mounts


def _docker_resource_args(options: list[str] | None = None) -> list[str]:
    configured = options or []
    args: list[str] = []
    if settings.ANALYSIS_DOCKER_MEMORY_LIMIT and not any(
        option == '--memory' or option.startswith('--memory=') for option in configured
    ):
        args.extend(['--memory', settings.ANALYSIS_DOCKER_MEMORY_LIMIT])
    if settings.ANALYSIS_DOCKER_CPU_LIMIT > 0 and not any(
        option == '--cpus' or option.startswith('--cpus=') for option in configured
    ):
        args.extend(['--cpus', str(settings.ANALYSIS_DOCKER_CPU_LIMIT)])
    return args


def _bounded_script_timeout(tool) -> int:
    default_timeout = 86400 if tool.is_long_running else 3600
    configured = (tool.env_config or {}).get('timeout', default_timeout)
    try:
        requested = int(configured)
    except (TypeError, ValueError):
        requested = default_timeout
    return max(1, min(requested, settings.ANALYSIS_TASK_RUNNING_TIMEOUT_SECONDS))


def create_task_notification(
    db: Session,
    user_id: int,
    task_id: int,
    task_name: str,
    tool_name: str,
    status: str,
) -> None:
    """
    创建任务完成通知（同步版本）
    
    :param db: 数据库会话
    :param user_id: 用户ID
    :param task_id: 任务ID
    :param task_name: 任务名称
    :param tool_name: 工具名称
    :param status: 任务状态 completed|failed
    """
    try:
        from backend.app.cloudTools.model import UserMessage
        
        if status == 'completed':
            msg_type = 'task_completed'
            title = f'任务完成: {task_name or tool_name}'
            content = f'您的分析任务「{task_name or tool_name}」已完成，点击查看结果。'
        else:
            msg_type = 'task_failed'
            title = f'任务失败: {task_name or tool_name}'
            content = f'您的分析任务「{task_name or tool_name}」执行失败，请查看详情。'
        
        msg = UserMessage(
            user_id=user_id,
            title=title,
            content=content,
            msg_type=msg_type,
            related_type='cloud_tool',
            related_id=task_id,
        )
        db.add(msg)
        db.commit()
        print(f"[Script Runner] Notification created: user_id={user_id}, task_id={task_id}, status={status}")
    except Exception as e:
        print(f"[Script Runner] Error creating notification: {e}")
        # 不抛出异常，避免影响主任务流程


def build_command(
    tool,
    script_path: str,
    input_files: dict,
    input_params: dict,
    output_dir: str,
) -> list[str]:
    """
    根据工具的环境配置构建执行命令
    
    :param tool: CloudTool 对象
    :param script_path: 脚本绝对路径
    :param input_files: 输入文件映射
    :param input_params: 输入参数
    :param output_dir: 输出目录
    :return: 命令列表
    """
    env_type = (tool.env_type or 'system').strip()
    env_config = tool.env_config or {}
    runner_type = tool.runner_type or 'r_script'
    validate_tool_arguments(tool, input_files, input_params)
    
    # 确定基础执行器
    if runner_type == 'r_script':
        base_executable = str(env_config.get('executable', 'Rscript')).strip()
    elif runner_type == 'python':
        base_executable = str(env_config.get('executable', 'python')).strip()
    else:
        base_executable = str(env_config.get('executable', runner_type)).strip()
    
    # 构建脚本参数
    script_args = []
    for key, file_path in input_files.items():
        script_args.extend([f'--{key}', file_path])
    for key, value in input_params.items():
        if value is not None and value != '':
            script_args.extend([f'--{key}', str(value)])
    script_args.extend(['--outdir', output_dir])
    
    # 根据环境类型构建命令
    if env_type in {'sif', 'singularity'}:
        # SIF/Singularity/Apptainer 容器执行
        image = env_config.get('image', '')
        if not image:
            raise RuntimeError('SIF 环境未配置镜像路径 image')
        if not os.path.exists(image):
            raise RuntimeError(f'SIF 镜像文件不存在: {image}')

        runtime = env_config.get('runtime') or env_config.get('container_runtime')
        if runtime:
            runtime_path = shutil.which(runtime) or runtime
        else:
            runtime_path = shutil.which('singularity') or shutil.which('apptainer')

        bind_paths = _as_list(env_config.get('bind_paths'))
        binds = []
        for bp in bind_paths:
            binds.extend(['-B', bp])

        if runtime_path:
            return [runtime_path, 'exec', *binds, image, base_executable, script_path, *script_args]

        docker_image = env_config.get('docker_image')
        use_docker = bool(env_config.get('use_docker') or docker_image)
        if not use_docker:
            raise RuntimeError(
                'SIF 环境需要安装 singularity 或 apptainer，或配置 use_docker=true 和 docker_image 通过 Docker 执行'
            )
        if not shutil.which('docker'):
            raise RuntimeError('SIF Docker 执行模式需要安装 docker')

        docker_image = docker_image or 'quay.io/singularity/singularity:v3.11.4'
        container_runtime = env_config.get('docker_runtime', env_config.get('sif_runtime'))
        if container_runtime is None and not docker_image.startswith('quay.io/singularity/singularity'):
            container_runtime = 'singularity'
        runtime_args = [container_runtime] if container_runtime else []
        docker_options = _validate_docker_options(_as_list(env_config.get('docker_options')))
        docker_resource_args = _docker_resource_args(docker_options)
        docker_volumes = _as_list(env_config.get('docker_volumes') or env_config.get('volumes'))

        auto_mounts = _build_auto_docker_mounts(
            script_path=script_path,
            output_dir=output_dir,
            input_files=input_files,
            image_path=image,
        )
        volumes = _dedupe([*docker_volumes, *auto_mounts])
        volume_args = []
        for volume in volumes:
            volume_args.extend(['-v', volume])

        return [
            'docker',
            'run',
            '--rm',
            *docker_resource_args,
            *docker_options,
            *volume_args,
            docker_image,
            *runtime_args,
            'exec',
            *binds,
            image,
            base_executable,
            script_path,
            *script_args,
        ]
    
    elif env_type == 'conda':
        # Conda 环境执行
        env_name = str(env_config.get('env_name', 'base')).strip()
        conda_path = str(env_config.get('conda_path', 'conda')).strip()
        launcher = [conda_path, 'run', '-n', env_name]
        if runner_type == 'r_script' and base_executable == 'Rscript':
            # Resolve R after Conda activates the environment, even if the worker's bin is first on PATH.
            return [
                *launcher, '/bin/sh', '-c', 'PATH="$CONDA_PREFIX/bin:$PATH" exec "$CONDA_PREFIX/bin/Rscript" "$@"',
                'Rscript', script_path, *script_args,
            ]
        return [*launcher, base_executable, script_path, *script_args]
    
    elif env_type == 'docker':
        # Docker 容器执行
        image = str(env_config.get('image', '')).strip()
        if not image:
            raise RuntimeError('Docker 环境未配置镜像名称 image')
        configured_volumes = _as_list(env_config.get('volumes') or env_config.get('bind_paths'))
        auto_mounts = _build_auto_docker_mounts(
            script_path=script_path,
            output_dir=output_dir,
            input_files=input_files,
        )
        volumes = _dedupe([*configured_volumes, *auto_mounts])
        vol_args = []
        for v in volumes:
            vol_args.extend(['-v', v])
        workdir = str(env_config.get('workdir', '/workspace')).strip() or '/workspace'
        docker_options = _validate_docker_options(_as_list(env_config.get('docker_options')))
        resource_args = _docker_resource_args(docker_options)
        return [
            'docker', 'run', '--rm',
            *resource_args,
            *docker_options,
            '-w', workdir,
            *vol_args,
            image,
            base_executable, script_path, *script_args
        ]
    
    else:
        # 系统默认环境
        return [base_executable, script_path, *script_args]


@shared_task(name='run_r_script', bind=True, max_retries=0)
def run_r_script(self, task_id: int) -> dict:
    """
    执行 R 脚本分析任务
    
    :param task_id: AnalysisTask ID
    :return: 执行结果
    """
    # 延迟导入模型，避免循环依赖
    from backend.app.cloudTools.model import AnalysisTask
    
    with sync_db_session() as db:
        # 获取任务信息
        stmt = select(AnalysisTask).where(AnalysisTask.id == task_id)
        result = db.execute(stmt)
        task = result.scalar_one_or_none()
        
        if not task:
            return {'status': 'error', 'message': f'Task {task_id} not found'}

        if task.status != 'pending':
            return {'status': task.status, 'message': '任务未处于等待执行状态'}
        if not task.output_dir:
            if claim_pending_analysis_task(db, task_id):
                finish_running_analysis_task(db, task_id, status='failed', error_message='任务缺少输出目录')
                finish_cancelled_analysis_task(db, task_id)
            db.refresh(task)
            return {'status': task.status, 'message': '任务缺少输出目录'}
        try:
            with execution_lock(Path(task.output_dir)) as lock_fd:
                if not claim_pending_analysis_task(db, task_id):
                    db.refresh(task)
                    return {'status': task.status}
                result = _run_claimed_task(db, task, lock_fd)
                if finish_cancelled_analysis_task(db, task_id):
                    return {'status': 'cancelled', 'message': '任务已由用户取消'}
                return result
        except BlockingIOError:
            return {'status': 'skipped', 'message': '任务已被领取'}


def _run_claimed_task(db, task, lock_fd: int) -> dict:
    from backend.app.cloudTools.model import AnalysisTask, CloudTool

    task_id = task.id
    db.refresh(task)
    
    # 获取工具配置
    tool_stmt = select(CloudTool).where(CloudTool.id == task.tool_id)
    tool_result = db.execute(tool_stmt)
    tool = tool_result.scalar_one_or_none()
    
    if not tool:
        finish_running_analysis_task(db, task_id, status='failed', error_message='Tool not found')
        return {'status': 'error', 'message': 'Tool not found'}
    
    try:
        # 构建命令 - 使用新的 tools 目录结构
        # script_path 格式: "volcano_plot/script/volcano.R" 或者绝对路径
        script_path_str = tool.script_path or ''
        if script_path_str.startswith('/') or ':' in script_path_str:
            # 绝对路径，直接使用
            script_path = script_path_str
        else:
            # 相对路径，基于 TOOLS_DIR
            script_path = str(TOOLS_DIR / script_path_str)
        output_dir = task.output_dir
        
        # 确保输出目录存在
        os.makedirs(output_dir, exist_ok=True)
        
        # 获取输入参数
        input_files = task.input_files or {}
        input_params = task.input_params or {}
        
        # 使用 build_command 构建命令（支持多种环境类型）
        cmd = build_command(
            tool=tool,
            script_path=script_path,
            input_files=input_files,
            input_params=input_params,
            output_dir=output_dir,
        )
        
        # 调试日志
        env_type = tool.env_type or 'system'
        print(f"[Script Runner] Environment: {env_type}")
        print(f"[Script Runner] Script path: {script_path}")
        print(f"[Script Runner] Script exists: {os.path.exists(script_path)}")
        print(f"[Script Runner] Command: {' '.join(cmd)}")
        print(f"[Script Runner] Input files: {input_files}")
        
        # 检查脚本文件是否存在
        if not os.path.exists(script_path):
            error_msg = f"Script not found: {script_path}"
            finish_running_analysis_task(db, task_id, status='failed', error_message=error_msg)
            return {'status': 'error', 'message': error_msg}
        
        manifest = {
            'task_id': task_id, 'tool_id': task.tool_id,
            'script_sha256': hashlib.sha256(Path(script_path).read_bytes()).hexdigest(),
            'parameters': input_params, 'environment_type': env_type,
            'environment_name': (tool.env_config or {}).get('env_name'),
            'started_at': _utc_now_naive().isoformat(),
        }
        manifest_path = Path(output_dir) / 'run_manifest.json'
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
        # 工具可缩短超时，但不能突破平台运行上限
        script_timeout = _bounded_script_timeout(tool)

        # 执行脚本 - 使用 Popen 实时写入日志文件
        log_path = os.path.join(output_dir, 'run.log')
        with open(log_path, 'w', encoding='utf-8') as log_file:
            log_file.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 开始执行...\n")
            log_file.write(f"命令: {' '.join(cmd)}\n")
            log_file.write("-" * 60 + "\n")
            log_file.flush()

            # The supervisor owns the child group and the execution lock. Closing stdin
            # requests cleanup, including when the Celery worker dies unexpectedly.
            process = subprocess.Popen(
                [sys.executable, process_control.__file__,
                 str(output_dir), str(settings.ANALYSIS_PROCESS_MEMORY_LIMIT_BYTES),
                 str(settings.ANALYSIS_PROCESS_CPU_LIMIT_SECONDS), *cmd],
                cwd=output_dir,
                stdin=subprocess.PIPE, stdout=log_file, stderr=subprocess.STDOUT,
                env=_sanitized_subprocess_env(), pass_fds=(lock_fd,), start_new_session=True,
            )
            deadline = time.monotonic() + script_timeout
            try:
                db.commit()
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(cmd=cmd, timeout=script_timeout)
                    try:
                        returncode = process.wait(timeout=min(2.0, remaining))
                        break
                    except subprocess.TimeoutExpired:
                        current_status = db.execute(
                            select(AnalysisTask.status).where(AnalysisTask.id == task_id)
                        ).scalar_one_or_none()
                        db.commit()
                        if current_status in ('cancelling', 'cancelled'):
                            log_file.write(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 任务已取消，终止进程\n")
                            return {'status': 'cancelled', 'message': '任务已由用户取消'}
            except subprocess.TimeoutExpired:
                log_file.write(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 超时终止\n")
                raise
            finally:
                process.stdin.close()
                process.wait()

            log_file.write(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 执行结束 (exit code: {returncode})\n")


        manifest.update(collect_result_manifest(output_dir, tool.output_config))
        manifest.update(exit_code=returncode, finished_at=_utc_now_naive().isoformat())
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
        if returncode != 0 or manifest['missing_required']:
            with open(log_path, 'rb') as handle:
                handle.seek(max(0, os.path.getsize(log_path) - 8000))
                error_msg = handle.read().decode('utf-8', errors='replace')[-2000:]
            if returncode == 0:
                error_msg = '分析未生成必要结果: ' + ', '.join(manifest['missing_required'])
            transitioned = finish_running_analysis_task(db, task_id, status='failed', error_message=error_msg)
            if transitioned:
                if tool.is_long_running:
                    create_task_notification(db, task.user_id, task_id, task.task_name, tool.title, 'failed')
                emit_task_notification_sync(
                    task.user_id,
                    f'分析任务「{task.task_name or tool.title}」执行失败',
                    {'task_type': 'cloud_tool', 'task_id': task_id, 'status': 'failed'},
                )
            return {'status': 'error', 'message': error_msg}
        
        # 任务完成
        transitioned = finish_running_analysis_task(db, task_id, status='completed')
        if transitioned:
            if tool.is_long_running:
                create_task_notification(db, task.user_id, task_id, task.task_name, tool.title, 'completed')
            emit_task_notification_sync(
                task.user_id,
                f'分析任务「{task.task_name or tool.title}」已完成',
                {'task_type': 'cloud_tool', 'task_id': task_id, 'status': 'completed'},
            )
        return {'status': 'completed', 'output_dir': output_dir}
            
    except subprocess.TimeoutExpired:
        transitioned = finish_running_analysis_task(
            db,
            task_id,
            status='failed',
            error_message='Script execution timeout',
        )
        if transitioned and tool:
            if tool.is_long_running:
                create_task_notification(db, task.user_id, task_id, task.task_name, tool.title, 'failed')
            emit_task_notification_sync(
                task.user_id,
                f'分析任务「{task.task_name or tool.title}」执行超时',
                {'task_type': 'cloud_tool', 'task_id': task_id, 'status': 'failed'},
            )
        return {'status': 'error', 'message': 'Script execution timeout'}
        
    except Exception as e:
        transitioned = finish_running_analysis_task(
            db,
            task_id,
            status='failed',
            error_message=str(e)[:2000],
        )
        if transitioned and tool:
            if tool.is_long_running:
                create_task_notification(db, task.user_id, task_id, task.task_name, tool.title, 'failed')
            emit_task_notification_sync(
                task.user_id,
                f'分析任务「{task.task_name or tool.title}」执行异常',
                {'task_type': 'cloud_tool', 'task_id': task_id, 'status': 'failed'},
            )
        return {'status': 'error', 'message': str(e)}
