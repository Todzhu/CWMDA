from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pyrate_limiter import Duration, Rate

from backend.app.admin.schema.token import GetLoginToken
from backend.common.response.response_schema import ResponseSchemaModel, response_base
from backend.common.security.cookie import set_refresh_cookie, verify_trusted_browser_origin
from backend.plugin.oauth2.schema.oauth2 import OAuth2ExchangeParam
from backend.plugin.oauth2.service.oauth2_service import oauth2_service
from backend.utils.limiter import RateLimiter
from backend.utils.timezone import timezone

router = APIRouter()


@router.post(
    '/exchange',
    summary='使用一次性授权码完成 OAuth2 登录',
    dependencies=[
        Depends(RateLimiter(Rate(10, Duration.MINUTE))),
        Depends(verify_trusted_browser_origin),
    ],
)
async def exchange_oauth2_code(
    data: OAuth2ExchangeParam,
    request: Request,
    response: Response,
) -> ResponseSchemaModel[GetLoginToken]:
    try:
        exchange = await oauth2_service.consume_exchange_code(data.code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail='OAuth2 登录凭证无效或已过期') from exc

    set_refresh_cookie(
        response,
        exchange.refresh_token,
        expires=timezone.to_utc(exchange.refresh_token_expire_time),
        request=request,
    )
    return response_base.success(data=exchange.login_token)
