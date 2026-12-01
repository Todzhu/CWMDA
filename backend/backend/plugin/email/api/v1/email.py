import secrets

from typing import Annotated

from fastapi import APIRouter, Body, Request

from backend.common.exception import errors
from backend.common.response.response_schema import ResponseModel, response_base
from backend.common.security.jwt import DependsJwtAuth
from backend.core.conf import settings
from backend.database.db import CurrentSession
from backend.database.redis import redis_client
from backend.plugin.email.utils.send import send_email

router = APIRouter()


@router.post('/captcha', summary='发送电子邮件验证码', dependencies=[DependsJwtAuth])
async def send_email_captcha(
    request: Request,
    db: CurrentSession,
    recipients: Annotated[str | list[str], Body(embed=True, description='邮件接收者')],
) -> ResponseModel:
    if isinstance(recipients, list):
        if len(recipients) != 1:
            raise errors.RequestError(msg='仅支持向单个邮箱发送绑定验证码')
        recipient_email = recipients[0].strip().lower()
    else:
        recipient_email = recipients.strip().lower()
    if not recipient_email or '@' not in recipient_email:
        raise errors.RequestError(msg='请输入有效的邮箱地址')

    code = ''.join(secrets.choice('123456789') for _ in range(6))
    captcha_key = f'{settings.EMAIL_CAPTCHA_REDIS_PREFIX}:bind:{request.user.id}:{recipient_email}'
    await redis_client.delete(f'{captcha_key}:attempts')
    await redis_client.set(
        captcha_key,
        code,
        ex=settings.EMAIL_CAPTCHA_EXPIRE_SECONDS,
    )
    content = {
        'action_text': '邮箱绑定',
        'code': code,
        'expired': int(settings.EMAIL_CAPTCHA_EXPIRE_SECONDS / 60),
        'title': 'CWMDA 验证码',
    }
    await send_email(db, recipient_email, 'CWMDA 验证码', content, 'captcha.html')
    return response_base.success()
