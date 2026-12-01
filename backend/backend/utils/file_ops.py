from pathlib import Path

from anyio import open_file
from fastapi import UploadFile

from backend.common.exception import errors
from backend.common.log import log
from backend.core.conf import settings
from backend.core.path_conf import UPLOAD_DIR
from backend.utils.timezone import timezone


def _sanitize_upload_filename(raw_filename: str | None) -> tuple[str, str]:
    """提取安全的文件主干名与小写扩展名（不含路径）"""
    safe_name = Path(raw_filename or '').name.strip()
    if not safe_name or safe_name in {'.', '..'} or '/' in safe_name or '\\' in safe_name or '\x00' in safe_name:
        raise errors.RequestError(msg='无效的文件名')
    path = Path(safe_name)
    file_ext = path.suffix.lstrip('.').lower()
    if not file_ext:
        raise errors.RequestError(msg='未知的文件类型')
    stem = path.stem.strip() or 'upload'
    return stem, file_ext


def build_filename(file: UploadFile) -> str:
    """
    构建安全文件名

    :param file: FastAPI 上传文件对象
    :return:
    """
    timestamp = int(timezone.now().timestamp())
    stem, file_ext = _sanitize_upload_filename(file.filename)
    return f'{stem}_{timestamp}.{file_ext}'


def upload_file_verify(file: UploadFile) -> int:
    """
    文件验证

    :param file: FastAPI 上传文件对象
    :return: 允许的最大字节数
    """
    _, file_ext = _sanitize_upload_filename(file.filename)

    if file_ext in settings.UPLOAD_IMAGE_EXT_INCLUDE:
        max_size = settings.UPLOAD_IMAGE_SIZE_MAX
        if file.size is not None and file.size > max_size:
            raise errors.RequestError(msg='图片超出最大限制，请重新选择')
        return max_size
    if file_ext in settings.UPLOAD_VIDEO_EXT_INCLUDE:
        max_size = settings.UPLOAD_VIDEO_SIZE_MAX
        if file.size is not None and file.size > max_size:
            raise errors.RequestError(msg='视频超出最大限制，请重新选择')
        return max_size
    raise errors.RequestError(msg=f'此文件格式 {file_ext} 暂不支持')


async def upload_file(file: UploadFile, *, max_size: int | None = None) -> str:
    """
    上传文件

    :param file: FastAPI 上传文件对象
    :param max_size: 最大允许字节数
    :return:
    """
    effective_max_size = max_size if max_size is not None else upload_file_verify(file)
    filename = build_filename(file)
    upload_root = UPLOAD_DIR.resolve()
    target_path = (upload_root / filename).resolve()
    if target_path.parent != upload_root:
        raise errors.RequestError(msg='无效的文件路径')

    written = 0
    try:
        async with await open_file(target_path, mode='wb') as fb:
            while True:
                content = await file.read(settings.UPLOAD_READ_SIZE)
                if not content:
                    break
                written += len(content)
                if written > effective_max_size:
                    raise errors.PayloadTooLargeError(msg='上传文件超出最大限制，请重新选择')
                await fb.write(content)
    except errors.PayloadTooLargeError:
        target_path.unlink(missing_ok=True)
        raise
    except Exception as e:
        target_path.unlink(missing_ok=True)
        log.error(f'上传文件 {filename} 失败：{e!s}')
        raise errors.RequestError(msg='上传文件失败')
    finally:
        await file.close()
    return filename
