import hashlib
import hmac
import random
import secrets

from fastapi import Request, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.background import BackgroundTask, BackgroundTasks

from backend.app.admin.crud.crud_dept import dept_dao
from backend.app.admin.crud.crud_menu import menu_dao
from backend.app.admin.crud.crud_role import role_dao
from backend.app.admin.crud.crud_user import user_dao
from backend.app.admin.model import User
from backend.app.admin.schema.dept import CreateDeptParam
from backend.app.admin.schema.role import CreateRoleParam, UpdateRoleMenuParam
from backend.app.admin.schema.token import GetLoginToken, GetNewToken
from backend.app.admin.schema.user import (
    AddUserParam,
    AuthLoginParam,
    PasswordResetEmailCaptchaParam,
    PasswordResetParam,
    RegisterEmailCaptchaParam,
    RegisterParam,
)
from backend.app.admin.service.login_log_service import login_log_service
from backend.app.admin.service.user_password_history_service import password_security_service
from backend.app.admin.service.user_service import user_service
from backend.app.admin.utils.password_security import password_verify, validate_new_password
from backend.common.context import ctx
from backend.common.enums import LoginLogStatusType, StatusType
from backend.common.exception import errors
from backend.common.i18n import t
from backend.common.log import log
from backend.common.response.response_code import CustomErrorCode
from backend.common.security.cookie import delete_refresh_cookie, set_refresh_cookie
from backend.common.security.jwt import (
    create_access_token,
    create_new_token,
    create_refresh_token,
    get_token,
    jwt_decode,
)
from backend.core.conf import settings
from backend.database.db import uuid4_str
from backend.database.redis import redis_client
from backend.utils.dynamic_config import load_login_config
from backend.utils.timezone import timezone


async def send_auth_email(
    db: AsyncSession,
    recipients: str | list[str],
    subject: str,
    content: str | dict,
    template: str | None = None,
) -> None:
    """Load the email plugin only for flows that actually send mail."""
    from backend.plugin.email.utils.send import send_email

    await send_email(db, recipients, subject, content, template)


class AuthService:
    """认证服务类"""

    REGISTER_EMAIL_DOMAIN = 'cwmda.com'
    REGISTER_EMAIL_CAPTCHA_PURPOSE = 'register'
    REGISTER_DEFAULT_DEPT_NAME = 'CWMDA\u7528\u6237'
    REGISTER_DEFAULT_ROLE_NAME = '\u666e\u901a\u7528\u6237'
    REGISTER_DEFAULT_MENU_PATHS = {'/analytics', '/tools', '/mock-report', '/my-task'}
    PASSWORD_RESET_GENERIC_MESSAGE = '如果该邮箱已绑定账户，验证码将发送至邮箱'
    PASSWORD_RESET_INVALID_CODE_MESSAGE = '验证码错误或已过期，请重新获取'

    @classmethod
    def _normalize_register_email(cls, email: str) -> str:
        normalized = email.strip().lower()
        if normalized.rsplit('@', 1)[-1] != cls.REGISTER_EMAIL_DOMAIN:
            raise errors.RequestError(msg='Only @cwmda.com email addresses are allowed')
        return normalized

    @classmethod
    def _register_email_captcha_key(cls, email: str) -> str:
        return f'{settings.EMAIL_CAPTCHA_REDIS_PREFIX}:{cls.REGISTER_EMAIL_CAPTCHA_PURPOSE}:{email}'

    @staticmethod
    def _normalize_password_reset_email(email: str) -> str:
        return email.strip().lower()

    @staticmethod
    def _password_reset_email_hash(email: str) -> str:
        return hashlib.sha256(email.encode('utf-8')).hexdigest()

    @classmethod
    def _password_reset_key(cls, email: str) -> str:
        return f'{settings.PASSWORD_RESET_REDIS_PREFIX}:code:{cls._password_reset_email_hash(email)}'

    @classmethod
    def _password_reset_cooldown_key(cls, email: str) -> str:
        return f'{settings.PASSWORD_RESET_REDIS_PREFIX}:cooldown:{cls._password_reset_email_hash(email)}'

    @classmethod
    def _password_reset_hourly_key(cls, email: str) -> str:
        return f'{settings.PASSWORD_RESET_REDIS_PREFIX}:hourly:{cls._password_reset_email_hash(email)}'

    @classmethod
    def _password_reset_lock_key(cls, email: str) -> str:
        return f'{settings.PASSWORD_RESET_REDIS_PREFIX}:lock:{cls._password_reset_email_hash(email)}'

    @staticmethod
    def _password_reset_code_hash(email: str, code: str) -> str:
        return hmac.new(
            settings.TOKEN_SECRET_KEY.encode('utf-8'),
            f'{email}:{code}'.encode(),
            hashlib.sha256,
        ).hexdigest()

    async def send_password_reset_email_captcha(
        self,
        *,
        db: AsyncSession,
        obj: PasswordResetEmailCaptchaParam,
    ) -> None:
        email = self._normalize_password_reset_email(obj.email)
        cooldown_key = self._password_reset_cooldown_key(email)
        cooldown_acquired = await redis_client.set(
            cooldown_key,
            '1',
            ex=settings.PASSWORD_RESET_SEND_COOLDOWN_SECONDS,
            nx=True,
        )
        if not cooldown_acquired:
            raise errors.RequestError(msg='验证码发送过于频繁，请稍后再试')

        hourly_key = self._password_reset_hourly_key(email)
        hourly_count = await redis_client.incr(hourly_key)
        if hourly_count == 1:
            await redis_client.expire(hourly_key, 60 * 60)
        if hourly_count > settings.PASSWORD_RESET_SEND_LIMIT_PER_HOUR:
            raise errors.RequestError(msg='验证码请求次数过多，请稍后再试')

        user = await user_dao.check_email(db, email) or await user_dao.get_by_username(db, email)
        code = f'{secrets.randbelow(1_000_000):06d}'
        reset_key = self._password_reset_key(email)
        await redis_client.hset(
            reset_key,
            mapping={
                'user_id': str(user.id if user else 0),
                'code_hash': self._password_reset_code_hash(email, code),
                'attempts': '0',
            },
        )
        await redis_client.expire(reset_key, settings.PASSWORD_RESET_CAPTCHA_EXPIRE_SECONDS)

        if not user:
            return

        content = {
            'action_text': '密码重置',
            'code': code,
            'expired': max(1, int(settings.PASSWORD_RESET_CAPTCHA_EXPIRE_SECONDS / 60)),
            'title': 'CWMDA 密码重置验证码',
        }
        try:
            await send_auth_email(db, email, 'CWMDA 密码重置验证码', content, 'captcha.html')
        except Exception:
            await redis_client.delete(reset_key, cooldown_key)
            raise

    async def reset_password_with_email_captcha(
        self,
        *,
        db: AsyncSession,
        obj: PasswordResetParam,
    ) -> None:
        email = self._normalize_password_reset_email(obj.email)
        reset_key = self._password_reset_key(email)
        lock_key = self._password_reset_lock_key(email)
        lock_token = secrets.token_urlsafe(18)
        lock_acquired = await redis_client.set(
            lock_key,
            lock_token,
            ex=settings.PASSWORD_RESET_LOCK_SECONDS,
            nx=True,
        )
        if not lock_acquired:
            raise errors.RequestError(msg='密码重置正在处理中，请稍后再试')

        try:
            record = await redis_client.hgetall(reset_key)
            if not record:
                raise errors.RequestError(msg=self.PASSWORD_RESET_INVALID_CODE_MESSAGE)

            attempts = int(record.get('attempts') or 0)
            if attempts >= settings.PASSWORD_RESET_MAX_VERIFY_ATTEMPTS:
                await redis_client.delete(reset_key)
                raise errors.RequestError(msg=self.PASSWORD_RESET_INVALID_CODE_MESSAGE)

            expected_hash = str(record.get('code_hash') or '')
            actual_hash = self._password_reset_code_hash(email, obj.captcha)
            if not expected_hash or not hmac.compare_digest(expected_hash, actual_hash):
                attempts = await redis_client.hincrby(reset_key, 'attempts', 1)
                if attempts >= settings.PASSWORD_RESET_MAX_VERIFY_ATTEMPTS:
                    await redis_client.delete(reset_key)
                raise errors.RequestError(msg=self.PASSWORD_RESET_INVALID_CODE_MESSAGE)

            try:
                user_id = int(record.get('user_id') or 0)
            except (TypeError, ValueError):
                user_id = 0
            user = await user_dao.get(db, user_id) if user_id > 0 else None
            user_values = (user.email, user.username) if user else ()
            user_emails = {self._normalize_password_reset_email(value) for value in user_values if value}
            if not user or email not in user_emails:
                await redis_client.delete(reset_key)
                raise errors.RequestError(msg=self.PASSWORD_RESET_INVALID_CODE_MESSAGE)

            await user_service.reset_password(db=db, pk=user.id, password=obj.new_password)
            await redis_client.delete(reset_key)
        finally:
            release_script = """
            if redis.call('get', KEYS[1]) == ARGV[1] then
                return redis.call('del', KEYS[1])
            end
            return 0
            """
            await redis_client.eval(release_script, 1, lock_key, lock_token)

    @staticmethod
    async def user_verify(db: AsyncSession, username: str, password: str) -> tuple[User, int | None]:
        """
        验证用户名和密码

        :param db: 数据库会话
        :param username: 用户名
        :param password: 密码
        :return:
        """
        user = await user_dao.get_by_username(db, username)
        if not user:
            raise errors.NotFoundError(msg='用户名或密码有误')

        await password_security_service.check_status(user.id, user.status)

        if user.password is None or not password_verify(password, user.password):
            await password_security_service.handle_login_failure(db, user.id)
            raise errors.AuthorizationError(msg='用户名或密码有误')

        days_remaining = await password_security_service.check_password_expiry_status(
            db, user.last_password_changed_time
        )

        await password_security_service.handle_login_success(user.id)

        return user, days_remaining

    async def send_register_email_captcha(self, *, db: AsyncSession, obj: RegisterEmailCaptchaParam) -> None:
        """
        Send registration email captcha

        :param db: database session
        :param obj: registration email captcha params
        :return:
        """
        email = self._normalize_register_email(obj.email)
        if await user_dao.get_by_username(db, email) or await user_dao.check_email(db, email):
            raise errors.ConflictError(msg='Email already registered')

        code = ''.join(secrets.choice('123456789') for _ in range(6))
        content = {
            'action_text': '账号注册',
            'code': code,
            'expired': int(settings.EMAIL_CAPTCHA_EXPIRE_SECONDS / 60),
            'title': 'CWMDA 注册验证码',
        }
        await send_auth_email(db, email, 'CWMDA 注册验证码', content, 'captcha.html')
        captcha_key = self._register_email_captcha_key(email)
        await redis_client.delete(f'{captcha_key}:attempts')
        await redis_client.set(
            captcha_key,
            code,
            ex=settings.EMAIL_CAPTCHA_EXPIRE_SECONDS,
        )

    @staticmethod
    async def _ensure_register_defaults(db: AsyncSession) -> tuple[int, int]:
        dept = await dept_dao.get_by_name(db, AuthService.REGISTER_DEFAULT_DEPT_NAME)
        if not dept:
            await dept_dao.create(
                db,
                CreateDeptParam(
                    name=AuthService.REGISTER_DEFAULT_DEPT_NAME,
                    parent_id=None,
                    sort=999,
                    leader=None,
                    phone=None,
                    email=None,
                    status=StatusType.enable,
                ),
            )
            await db.flush()
            dept = await dept_dao.get_by_name(db, AuthService.REGISTER_DEFAULT_DEPT_NAME)

        role = await role_dao.get_by_name(db, AuthService.REGISTER_DEFAULT_ROLE_NAME)
        if not role:
            await role_dao.create(
                db,
                CreateRoleParam(
                    name=AuthService.REGISTER_DEFAULT_ROLE_NAME,
                    status=StatusType.enable,
                    is_filter_scopes=True,
                    remark='Self-service registration default role',
                ),
            )
            await db.flush()
            role = await role_dao.get_by_name(db, AuthService.REGISTER_DEFAULT_ROLE_NAME)
            if role:
                menus = await menu_dao.get_all(db, None, StatusType.enable)
                default_menu_ids = [
                    menu.id
                    for menu in menus
                    if menu.path in AuthService.REGISTER_DEFAULT_MENU_PATHS and menu.parent_id is None
                ]
                if default_menu_ids:
                    await role_dao.update_menus(db, role.id, UpdateRoleMenuParam(menus=default_menu_ids))

        if not dept or not role:
            raise errors.ServerError(msg='Failed to create registration defaults')

        existing_menus = await role_dao.get_menus(db, role.id)
        if not existing_menus:
            menus = await menu_dao.get_all(db, None, StatusType.enable)
            default_menu_ids = [
                menu.id
                for menu in menus
                if menu.path in AuthService.REGISTER_DEFAULT_MENU_PATHS and menu.parent_id is None
            ]
            if default_menu_ids:
                await role_dao.update_menus(db, role.id, UpdateRoleMenuParam(menus=default_menu_ids))

        return dept.id, role.id

    async def register(self, *, db: AsyncSession, obj: RegisterParam) -> None:
        """
        Self-service user registration

        :param db: database session
        :param obj: registration params
        :return:
        """
        email = self._normalize_register_email(obj.email)
        captcha_key = self._register_email_captcha_key(email)
        attempt_key = f'{captcha_key}:attempts'
        captcha_code = await redis_client.get(captcha_key)
        if not captcha_code:
            raise errors.RequestError(msg='Verification code expired, please request a new one')
        if not hmac.compare_digest(captcha_code.lower(), obj.captcha.strip().lower()):
            attempts = await redis_client.incr(attempt_key)
            if attempts == 1:
                await redis_client.expire(attempt_key, settings.EMAIL_CAPTCHA_EXPIRE_SECONDS)
            if attempts >= 5:
                await redis_client.delete(captcha_key, attempt_key)
                raise errors.RequestError(msg='Verification code attempts exceeded, please request a new one')
            raise errors.CustomError(error=CustomErrorCode.CAPTCHA_ERROR)
        await redis_client.delete(captcha_key, attempt_key)
        if await user_dao.get_by_username(db, email) or await user_dao.check_email(db, email):
            raise errors.ConflictError(msg='Email already registered')
        if obj.password != obj.confirm_password:
            raise errors.RequestError(msg='Passwords do not match')

        await validate_new_password(db, None, obj.password)
        dept_id, role_id = await self._ensure_register_defaults(db)
        nickname = email.split('@', 1)[0]
        await user_dao.add(
            db,
            AddUserParam(
                username=email,
                password=obj.password,
                nickname=nickname,
                email=email,
                phone=None,
                dept_id=dept_id,
                roles=[role_id],
            ),
        )
        await db.flush()
        user = await user_dao.get_by_username(db, email)
        if not user:
            raise errors.ServerError(msg='Failed to create registered user')
        await user_dao.set_staff(db, user.id, is_staff=True)
        await redis_client.delete(self._register_email_captcha_key(email))

    async def login(
        self,
        *,
        db: AsyncSession,
        response: Response,
        obj: AuthLoginParam,
        background_tasks: BackgroundTasks,
        request: Request | None = None,
    ) -> GetLoginToken:
        """
        用户登录

        :param db: 数据库会话
        :param response: 响应对象
        :param obj: 登录参数
        :param background_tasks: 后台任务
        :return:
        """
        user = None
        try:
            await load_login_config(db)
            if settings.LOGIN_CAPTCHA_ENABLED:
                if not obj.uuid or not obj.captcha:
                    raise errors.RequestError(msg=t('error.captcha.invalid'))
                captcha_key = f'{settings.LOGIN_CAPTCHA_REDIS_PREFIX}:{obj.uuid}'
                captcha_code = await redis_client.get(captcha_key)
                if not captcha_code:
                    raise errors.RequestError(msg=t('error.captcha.expired'))
                await redis_client.delete(captcha_key)
                if captcha_code.lower() != obj.captcha.lower():
                    raise errors.CustomError(error=CustomErrorCode.CAPTCHA_ERROR)

            user, days_remaining = await self.user_verify(db, obj.username, obj.password)
            await user_dao.update_login_time(db, obj.username)
            await db.refresh(user)
            access_token_data = await create_access_token(
                user.id,
                multi_login=user.is_multi_login,
                # extra info
                username=user.username,
                nickname=user.nickname,
                last_login_time=timezone.to_str(user.last_login_time),
                ip=ctx.ip,
                os=ctx.os,
                browser=ctx.browser,
                device=ctx.device,
            )
            refresh_token_data = await create_refresh_token(
                access_token_data.session_uuid,
                user.id,
                multi_login=user.is_multi_login,
                remember_me=obj.remember_me,
            )
            set_refresh_cookie(
                response,
                refresh_token_data.refresh_token,
                expires=timezone.to_utc(refresh_token_data.refresh_token_expire_time),
                persistent=obj.remember_me,
                request=request,
            )
        except errors.NotFoundError as e:
            log.error('登陆错误: 用户名不存在')
            raise errors.NotFoundError(msg=e.msg)
        except (errors.RequestError, errors.CustomError) as e:
            if not user:
                log.error(f'登陆错误: {e.msg}')
            task = BackgroundTask(
                login_log_service.create,
                user_uuid=user.uuid if user else uuid4_str(),
                username=obj.username,
                login_time=timezone.now(),
                status=LoginLogStatusType.fail.value,
                msg=e.msg,
            )
            raise errors.RequestError(code=e.code, msg=e.msg, background=task)
        except Exception as e:
            log.error(f'登陆错误: {e}')
            raise
        else:
            background_tasks.add_task(
                login_log_service.create,
                user_uuid=user.uuid,
                username=obj.username,
                login_time=timezone.now(),
                status=LoginLogStatusType.success.value,
                msg=t('success.login.success'),
            )
            data = GetLoginToken(
                access_token=access_token_data.access_token,
                access_token_expire_time=access_token_data.access_token_expire_time,
                session_uuid=access_token_data.session_uuid,
                password_expire_days_remaining=days_remaining,
                user=user,  # type: ignore
            )
            return data

    @staticmethod
    async def get_codes(*, db: AsyncSession, request: Request) -> list[str]:
        """
        获取用户权限码

        :param db: 数据库会话
        :param request: FastAPI 请求对象
        :return:
        """
        codes = set()
        if request.user.is_superuser:
            menus = await menu_dao.get_all(db, None, None)
            for menu in menus:
                if menu.status == StatusType.enable and menu.perms:
                    codes.update(menu.perms.split(','))
        else:
            roles = [role for role in request.user.roles if role.status == StatusType.enable]
            if roles:
                for role in roles:
                    for menu in role.menus:
                        if menu.status == StatusType.enable and menu.perms:
                            codes.update(menu.perms.split(','))

        return list(codes)

    @staticmethod
    async def refresh_token(*, db: AsyncSession, request: Request, response: Response) -> GetNewToken:
        """
        刷新令牌

        :param db: 数据库会话
        :param request: FastAPI 请求对象
        :param response: FastAPI 响应对象
        :return:
        """
        refresh_token = request.cookies.get(settings.COOKIE_REFRESH_TOKEN_KEY)
        if not refresh_token:
            raise errors.RequestError(msg='Refresh Token 已过期，请重新登录')

        token_payload = jwt_decode(refresh_token)
        user = await user_dao.get(db, token_payload.user_id)
        if not user:
            raise errors.NotFoundError(msg='用户不存在')
        if not user.status:
            raise errors.AuthorizationError(msg='用户已被锁定, 请联系统管理员')
        if not user.is_multi_login and [
            key
            for key in await redis_client.get_prefix(f'{settings.TOKEN_REDIS_PREFIX}:{user.id}:*')
            if not key.endswith(f':{token_payload.session_uuid}')
        ]:
            raise errors.ForbiddenError(msg='此用户已在异地登录，请重新登录并及时修改密码')
        new_token = await create_new_token(
            refresh_token,
            token_payload.session_uuid,
            user.id,
            multi_login=user.is_multi_login,
            remember_me=token_payload.remember_me,
            # extra info
            username=user.username,
            nickname=user.nickname,
            last_login_time=timezone.to_str(user.last_login_time),
            ip=ctx.ip,
            os=ctx.os,
            browser=ctx.browser,
            device=ctx.device,
        )
        set_refresh_cookie(
            response,
            new_token.new_refresh_token,
            expires=timezone.to_utc(new_token.new_refresh_token_expire_time),
            persistent=token_payload.remember_me,
            request=request,
        )
        data = GetNewToken(
            access_token=new_token.new_access_token,
            access_token_expire_time=new_token.new_access_token_expire_time,
            session_uuid=new_token.session_uuid,
        )
        return data

    @staticmethod
    async def logout(*, request: Request, response: Response) -> None:
        """
        用户登出

        :param request: FastAPI 请求对象
        :param response: FastAPI 响应对象
        :return:
        """
        refresh_token = request.cookies.get(settings.COOKIE_REFRESH_TOKEN_KEY)
        token_payload = None
        try:
            try:
                token = get_token(request)
                token_payload = jwt_decode(token, verify_exp=False)
            except errors.TokenError:
                if refresh_token:
                    token_payload = jwt_decode(refresh_token, verify_exp=False)
        except errors.TokenError:
            return
        finally:
            delete_refresh_cookie(response, request=request)

        if not token_payload:
            return
        user_id = token_payload.user_id
        session_uuid = token_payload.session_uuid
        await redis_client.delete(f'{settings.TOKEN_REDIS_PREFIX}:{user_id}:{session_uuid}')
        await redis_client.delete(f'{settings.TOKEN_EXTRA_INFO_REDIS_PREFIX}:{user_id}:{session_uuid}')
        if refresh_token:
            await redis_client.delete(f'{settings.TOKEN_REFRESH_REDIS_PREFIX}:{user_id}:{session_uuid}')


auth_service: AuthService = AuthService()
