import time

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from backend.common.context import ctx
from backend.common.log import log
from backend.common.observability.prometheus import (
    PROMETHEUS_APP_NAME,
    PROMETHEUS_REQUEST_COUNTER,
    PROMETHEUS_REQUEST_IN_PROGRESS_GAUGE,
)
from backend.core.conf import settings
from backend.utils.timezone import timezone


def get_metric_path(request: Request) -> str:
    """Use matched route template for Prometheus labels to prevent unbounded cardinality."""
    route = request.scope.get('route')
    route_path = getattr(route, 'path', None)
    if isinstance(route_path, str) and route_path:
        return route_path
    return '__unmatched__'


class AccessMiddleware(BaseHTTPMiddleware):
    """访问日志中间件"""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        """
        处理请求并记录访问日志

        :param request: FastAPI 请求对象
        :param call_next: 下一个中间件或路由处理函数
        :return:
        """
        perf_time = time.perf_counter()
        ctx.perf_time = perf_time

        start_time = timezone.now()
        ctx.start_time = start_time

        path = request.url.path
        method = request.method

        if method != 'OPTIONS':
            if path.startswith('/singlecell-lab/api/files/'):
                log_path = '/singlecell-lab/api/files/[redacted]'
            else:
                log_path = path if not request.url.query else path + '?' + request.url.query
            log.debug(f'--> 请求开始[{log_path}]')

        is_api_v1 = path.startswith(settings.FASTAPI_API_V1_PATH)
        in_progress_label = settings.FASTAPI_API_V1_PATH
        if is_api_v1:
            PROMETHEUS_REQUEST_IN_PROGRESS_GAUGE.labels(
                app_name=PROMETHEUS_APP_NAME,
                method=method,
                path=in_progress_label,
            ).inc()

        try:
            response = await call_next(request)
        finally:
            if is_api_v1:
                metric_path = get_metric_path(request)
                PROMETHEUS_REQUEST_COUNTER.labels(
                    app_name=PROMETHEUS_APP_NAME,
                    method=method,
                    path=metric_path,
                ).inc()
                PROMETHEUS_REQUEST_IN_PROGRESS_GAUGE.labels(
                    app_name=PROMETHEUS_APP_NAME,
                    method=method,
                    path=in_progress_label,
                ).dec()

        return response
