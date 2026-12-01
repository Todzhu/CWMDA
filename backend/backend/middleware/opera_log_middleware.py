import json
import time

from asyncio import Queue
from typing import Any
from urllib.parse import parse_qs

from fastapi import Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from backend.app.admin.schema.opera_log import CreateOperaLogParam
from backend.app.admin.service.opera_log_service import opera_log_service
from backend.common.context import ctx
from backend.common.enums import StatusType
from backend.common.log import log
from backend.common.observability.prometheus import (
    PROMETHEUS_APP_NAME,
    PROMETHEUS_EXCEPTION_COUNTER,
    PROMETHEUS_REQUEST_COST_TIME_HISTOGRAM,
    PROMETHEUS_RESPONSE_COUNTER,
)
from backend.common.queue import batch_dequeue
from backend.common.response.response_code import StandardResponseCode
from backend.core.conf import settings
from backend.database.db import async_db_session
from backend.middleware.access_middleware import get_metric_path
from backend.utils.trace_id import get_request_trace_id


class OperaLogMiddleware(BaseHTTPMiddleware):
    """操作日志中间件"""

    opera_log_queue: Queue = Queue(maxsize=settings.OPERA_LOG_QUEUE_MAXSIZE)

    @staticmethod
    def should_log_operation(path: str) -> bool:
        if not path.startswith(settings.FASTAPI_API_V1_PATH):
            return False
        if path in settings.OPERA_LOG_PATH_EXCLUDE:
            return False
        return not any(path.startswith(prefix) for prefix in settings.OPERA_LOG_PATH_EXCLUDE_PREFIX)

    async def dispatch(self, request: Request, call_next: Any) -> Response:  # noqa: C901
        """
        处理请求并记录操作日志

        :param request: FastAPI 请求对象
        :param call_next: 下一个中间件或路由处理函数
        :return:
        """
        path = request.url.path
        method = request.method
        should_log_opera = self.should_log_operation(path)
        args = None
        if should_log_opera:
            try:
                args = await self.get_request_args(request)
            except Exception as exc:
                log.warning(f'操作日志请求参数采集失败，已跳过：{exc!s}')
        code = 200
        msg = 'Success'
        status = StatusType.enable
        elapsed = 0

        try:
            username = request.user.username
        except AttributeError:
            username = None

        try:
            response = await call_next(request)
        except Exception as e:
            elapsed = round((time.perf_counter() - ctx.perf_time) * 1000, 3)
            log.error(f'请求异常: {e!s}')

            if should_log_opera:
                code = getattr(e, 'code', StandardResponseCode.HTTP_500)
                msg = getattr(e, 'msg', str(e))
                status = StatusType.disable

            if path.startswith(settings.FASTAPI_API_V1_PATH):
                PROMETHEUS_EXCEPTION_COUNTER.labels(
                    app_name=PROMETHEUS_APP_NAME,
                    method=method,
                    path=get_metric_path(request),
                    exception_type=type(e).__name__,
                ).inc()

            raise
        else:
            elapsed = round((time.perf_counter() - ctx.perf_time) * 1000, 3)

            if should_log_opera:
                # 检查上下文中的异常信息
                for exception_key in [
                    '__request_http_exception__',
                    '__request_validation_exception__',
                    '__request_assertion_error__',
                    '__request_custom_exception__',
                ]:
                    exception = ctx.get(exception_key)
                    if exception:
                        code = exception.get('code')
                        msg = exception.get('msg')
                        status = StatusType.disable
                        log.error(f'请求异常: {msg}')
                        break

            if path.startswith(settings.FASTAPI_API_V1_PATH):
                PROMETHEUS_REQUEST_COST_TIME_HISTOGRAM.labels(
                    app_name=PROMETHEUS_APP_NAME, method=method, path=get_metric_path(request)
                ).observe(amount=elapsed, exemplar={'TraceID': get_request_trace_id()})
        finally:
            # summary 只能在请求后获取
            route = request.scope.get('route')
            summary = route.summary or '' if route else ''

            log.debug(f'接口摘要：[{summary}]')
            log.debug(f'请求地址：[{ctx.ip}]')
            log.debug(f'请求参数：{args}')

            if request.method != 'OPTIONS':
                log.debug('<-- 请求结束')

            if path.startswith(settings.FASTAPI_API_V1_PATH):
                log.info(f'{ctx.ip: <15} | {method: <8} | {code!s: <6} | {path} | {elapsed:.3f}ms')

            if should_log_opera and request.method != 'OPTIONS':
                opera_log_in = CreateOperaLogParam(
                    trace_id=get_request_trace_id(),
                    username=username,
                    method=method,
                    title=summary,
                    path=path,
                    ip=ctx.ip,
                    country=ctx.country,
                    region=ctx.region,
                    city=ctx.city,
                    user_agent=ctx.user_agent,
                    os=ctx.os,
                    browser=ctx.browser,
                    device=ctx.device,
                    args=args,
                    status=status,
                    code=str(code),
                    msg=msg,
                    cost_time=elapsed,
                    opera_time=ctx.start_time,
                )
                await self.opera_log_queue.put(opera_log_in)

            if path.startswith(settings.FASTAPI_API_V1_PATH):
                PROMETHEUS_RESPONSE_COUNTER.labels(
                    app_name=PROMETHEUS_APP_NAME, method=method, path=get_metric_path(request), status_code=code
                ).inc()

        return response

    async def get_request_args(self, request: Request) -> dict[str, Any] | None:  # noqa: C901
        """
        获取请求参数

        :param request: FastAPI 请求对象
        :return:
        """
        args: dict[str, Any] = {}

        # 查询参数
        query_params = dict(request.query_params)
        if query_params:
            args['query_params'] = self.desensitization(query_params)

        # 路径参数
        path_params = dict(request.path_params)
        if path_params:
            args['path_params'] = self.desensitization(path_params)

        content_type = request.headers.get('Content-Type', '').partition(';')[0].strip().lower()
        content_length = self._content_length(request)
        body_kind = self._supported_body_kind(content_type)

        if content_type and content_length != 0:
            if body_kind is None:
                args['body'] = self._omitted_body(content_type, content_length, 'unsupported_content_type')
            elif content_length is None:
                args['body'] = self._omitted_body(content_type, None, 'missing_content_length')
            elif content_length > settings.OPERA_LOG_BODY_READ_MAX_BYTES:
                args['body'] = self._omitted_body(content_type, content_length, 'body_too_large')
            else:
                body_data = await request.body()
                if len(body_data) > settings.OPERA_LOG_BODY_READ_MAX_BYTES:
                    args['body'] = self._omitted_body(content_type, len(body_data), 'body_too_large')
                elif body_data:
                    parsed_body = self._parse_body(body_data, body_kind)
                    if parsed_body is None:
                        args['body'] = self._omitted_body(content_type, len(body_data), 'invalid_body')
                    else:
                        args[body_kind] = self.desensitization(parsed_body)

        if args:
            args = self.truncate(args)

        return args or None

    @staticmethod
    def _content_length(request: Request) -> int | None:
        value = request.headers.get('Content-Length')
        if value is None:
            return None
        try:
            length = int(value)
        except ValueError:
            return None
        return max(length, 0)

    @staticmethod
    def _supported_body_kind(content_type: str) -> str | None:
        if content_type == 'application/json' or content_type.endswith('+json'):
            return 'json'
        if content_type == 'application/x-www-form-urlencoded':
            return 'form'
        return None

    @staticmethod
    def _parse_body(body: bytes, body_kind: str) -> Any | None:
        try:
            if body_kind == 'json':
                return json.loads(body)
            if body_kind == 'form':
                values = parse_qs(body.decode('utf-8'), keep_blank_values=True)
                return {key: items[0] if len(items) == 1 else items for key, items in values.items()}
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            return None
        return None

    @staticmethod
    def _omitted_body(content_type: str, content_length: int | None, reason: str) -> dict[str, Any]:
        return {
            '_omitted': True,
            'content_length': content_length,
            'content_type': content_type,
            'reason': reason,
        }

    @staticmethod
    def truncate(args: dict[str, Any]) -> dict[str, Any]:
        """
        截断处理

        :param args: 需要截断的请求参数字典
        :return:
        """
        max_size = settings.OPERA_LOG_SERIALIZED_MAX_BYTES

        try:
            args_str = json.dumps(args, ensure_ascii=False)
            args_size = len(args_str.encode('utf-8'))

            if args_size > max_size:
                return {
                    '_truncated': True,
                    '_original_size': args_size,
                    '_max_size': max_size,
                    '_message': f'数据过大已截断：原始大小 {args_size} 字节，限制 {max_size} 字节',
                }
        except Exception as e:
            log.error(f'请求参数截断处理失败：{e}')

        return args

    @staticmethod
    def desensitization(args: Any) -> Any:
        """
        脱敏处理

        :param args: 需要脱敏的参数字典
        :return:
        """
        redact_keys = {key.lower() for key in settings.OPERA_LOG_REDACT_KEYS}
        omit_keys = {key.lower() for key in settings.OPERA_LOG_OMIT_KEYS}
        return OperaLogMiddleware._sanitize_value(args, redact_keys=redact_keys, omit_keys=omit_keys)

    @staticmethod
    def _sanitize_value(value: Any, *, redact_keys: set[str], omit_keys: set[str], key: str | None = None) -> Any:
        normalized_key = key.lower() if key else None
        if normalized_key in redact_keys:
            return '[REDACTED]'
        if normalized_key in omit_keys:
            return OperaLogMiddleware._value_summary(value)

        if isinstance(value, dict):
            return {
                str(item_key): OperaLogMiddleware._sanitize_value(
                    item_value,
                    redact_keys=redact_keys,
                    omit_keys=omit_keys,
                    key=str(item_key),
                )
                for item_key, item_value in value.items()
            }
        if isinstance(value, (list, tuple)):
            return [
                OperaLogMiddleware._sanitize_value(item, redact_keys=redact_keys, omit_keys=omit_keys)
                for item in value
            ]
        if isinstance(value, str) and len(value.encode()) > settings.OPERA_LOG_VALUE_MAX_BYTES:
            return OperaLogMiddleware._value_summary(value)
        if isinstance(value, bytes):
            return OperaLogMiddleware._value_summary(value)
        return value

    @staticmethod
    def _value_summary(value: Any) -> dict[str, Any]:
        if isinstance(value, str):
            value_type = 'string'
            size_bytes = len(value.encode())
        elif isinstance(value, bytes):
            value_type = 'bytes'
            size_bytes = len(value)
        else:
            if isinstance(value, dict):
                value_type = 'object'
            elif isinstance(value, (list, tuple)):
                value_type = 'array'
            else:
                value_type = type(value).__name__
            size_bytes = len(json.dumps(value, ensure_ascii=False, separators=(',', ':'), default=str).encode())
        return {'_omitted': True, 'size_bytes': size_bytes, 'type': value_type}

    @classmethod
    async def consumer(cls) -> None:
        """操作日志消费者"""
        while True:
            logs = await batch_dequeue(
                cls.opera_log_queue,
                max_items=settings.OPERA_LOG_QUEUE_BATCH_CONSUME_SIZE,
                timeout=settings.OPERA_LOG_QUEUE_TIMEOUT,
            )
            if logs:
                try:
                    if settings.DATABASE_ECHO:
                        log.info('自动执行【操作日志批量创建】任务...')
                    async with async_db_session.begin() as db:
                        await opera_log_service.bulk_create(db=db, objs=logs)
                except Exception as e:
                    log.error(f'操作日志入库失败，丢失 {len(logs)} 条日志: {e}')
                finally:
                    for _ in range(len(logs)):
                        cls.opera_log_queue.task_done()
