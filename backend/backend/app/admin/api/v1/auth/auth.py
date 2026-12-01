from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, Response
from pyrate_limiter import Duration, Rate
from starlette.background import BackgroundTasks

from backend.app.admin.api.v1.monitor.online import list_user_sessions
from backend.app.admin.schema.token import GetLoginToken, GetNewToken, GetTokenDetail
from backend.app.admin.schema.user import (
    AuthLoginParam,
    PasswordResetEmailCaptchaParam,
    PasswordResetParam,
    RegisterEmailCaptchaParam,
    RegisterParam,
)
from backend.app.admin.service.auth_service import auth_service
from backend.app.singlecellLab.service import delete_session_cookie
from backend.common.response.response_schema import ResponseModel, ResponseSchemaModel, response_base
from backend.common.security.cookie import verify_trusted_browser_origin
from backend.common.security.jwt import DependsJwtAuth, revoke_token
from backend.core.conf import settings
from backend.database.db import CurrentSession, CurrentSessionTransaction
from backend.utils.limiter import RateLimiter, login_account_identifier

router = APIRouter()


@router.post(
    '/login',
    summary='用户登录',
    description='json 格式登录, 仅支持在第三方api工具调试, 例如: postman',
    dependencies=[
        Depends(RateLimiter(Rate(30, Duration.MINUTE))),
        Depends(RateLimiter(Rate(50, Duration.MINUTE * 15), identifier=login_account_identifier)),
        Depends(verify_trusted_browser_origin),
    ],
)
async def login(
    db: CurrentSessionTransaction,
    request: Request,
    response: Response,
    obj: AuthLoginParam,
    background_tasks: BackgroundTasks,
) -> ResponseSchemaModel[GetLoginToken]:
    data = await auth_service.login(
        db=db,
        request=request,
        response=response,
        obj=obj,
        background_tasks=background_tasks,
    )
    return response_base.success(data=data)


@router.post(
    '/register/email-captcha',
    summary='Send registration email captcha',
    dependencies=[Depends(RateLimiter(Rate(5, Duration.MINUTE)))],
)
async def send_register_email_captcha(db: CurrentSession, obj: RegisterEmailCaptchaParam) -> ResponseModel:
    await auth_service.send_register_email_captcha(db=db, obj=obj)
    return response_base.success()


@router.post(
    '/register',
    summary='User registration',
    dependencies=[Depends(RateLimiter(Rate(5, Duration.MINUTE)))],
)
async def register(db: CurrentSessionTransaction, obj: RegisterParam) -> ResponseModel:
    await auth_service.register(db=db, obj=obj)
    return response_base.success()


@router.post(
    '/password-reset/email-captcha',
    summary='发送密码重置邮箱验证码',
    dependencies=[Depends(RateLimiter(Rate(5, Duration.MINUTE * 15)))],
)
async def send_password_reset_email_captcha(
    db: CurrentSession,
    obj: PasswordResetEmailCaptchaParam,
) -> ResponseModel:
    await auth_service.send_password_reset_email_captcha(db=db, obj=obj)
    return ResponseModel(
        data={'cooldown_seconds': settings.PASSWORD_RESET_SEND_COOLDOWN_SECONDS},
        msg=auth_service.PASSWORD_RESET_GENERIC_MESSAGE,
    )


@router.post(
    '/password-reset',
    summary='使用邮箱验证码重置密码',
    dependencies=[Depends(RateLimiter(Rate(10, Duration.MINUTE * 15)))],
)
async def reset_password_with_email_captcha(
    db: CurrentSessionTransaction,
    obj: PasswordResetParam,
) -> ResponseModel:
    await auth_service.reset_password_with_email_captcha(db=db, obj=obj)
    return ResponseModel(msg='密码重置成功，请使用新密码登录')


@router.get('/codes', summary='获取所有授权码', description='适配 vben admin v5', dependencies=[DependsJwtAuth])
async def get_codes(db: CurrentSession, request: Request) -> ResponseSchemaModel[list[str]]:
    codes = await auth_service.get_codes(db=db, request=request)
    return response_base.success(data=codes)


@router.post('/refresh', summary='刷新 token', dependencies=[Depends(verify_trusted_browser_origin)])
async def refresh_token(db: CurrentSession, request: Request, response: Response) -> ResponseSchemaModel[GetNewToken]:
    data = await auth_service.refresh_token(db=db, request=request, response=response)
    return response_base.success(data=data)


@router.post('/logout', summary='用户登出')
async def logout(request: Request, response: Response) -> ResponseModel:
    await auth_service.logout(request=request, response=response)
    delete_session_cookie(response)
    return response_base.success()


@router.get('/sessions', summary='获取当前用户在线会话', dependencies=[DependsJwtAuth])
async def get_my_sessions(request: Request) -> ResponseSchemaModel[list[GetTokenDetail]]:
    data = await list_user_sessions(user_id=request.user.id)
    return response_base.success(data=data)


@router.delete('/sessions/{session_uuid}', summary='下线当前用户的指定会话', dependencies=[DependsJwtAuth])
async def revoke_my_session(
    request: Request,
    session_uuid: Annotated[str, Path(description='会话 UUID')],
) -> ResponseModel:
    await revoke_token(request.user.id, session_uuid)
    return response_base.success()
