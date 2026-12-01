# ruff: noqa: ANN001, ANN201, ANN202, ANN204, RUF029

import asyncio

import pytest

import backend.app.admin.service.auth_service as auth_module

from backend.app.admin.schema.user import PasswordResetEmailCaptchaParam, PasswordResetParam
from backend.common.exception import errors


class FakeRedis:
    def __init__(self):
        self.values = {}
        self.hashes = {}

    async def set(self, key, value, *, ex=None, nx=False):
        if nx and key in self.values:
            return False
        self.values[key] = value
        return True

    async def get(self, key):
        return self.values.get(key)

    async def incr(self, key):
        value = int(self.values.get(key, 0)) + 1
        self.values[key] = value
        return value

    async def expire(self, key, seconds):
        return bool(key in self.values or key in self.hashes)

    async def hset(self, key, *, mapping):
        self.hashes[key] = dict(mapping)

    async def hgetall(self, key):
        return dict(self.hashes.get(key, {}))

    async def hincrby(self, key, field, amount):
        record = self.hashes.setdefault(key, {})
        value = int(record.get(field, 0)) + amount
        record[field] = str(value)
        return value

    async def delete(self, *keys):
        deleted = 0
        for key in keys:
            deleted += int(key in self.values or key in self.hashes)
            self.values.pop(key, None)
            self.hashes.pop(key, None)
        return deleted

    async def eval(self, script, number_of_keys, key, token):
        if self.values.get(key) == token:
            return await self.delete(key)
        return 0


class FakeUserDao:
    def __init__(self, user=None):
        self.user = user

    async def check_email(self, db, email):
        return self.user if self.user and self.user.email == email else None

    async def get_by_username(self, db, email):
        return self.user if self.user and self.user.username == email else None

    async def get(self, db, user_id):
        return self.user if self.user and self.user.id == user_id else None


class FakeUserService:
    def __init__(self):
        self.calls = []

    async def reset_password(self, *, db, pk, password):
        self.calls.append((pk, password))
        return 1


def _install_fakes(monkeypatch, user=None):
    fake_redis = FakeRedis()
    fake_user_service = FakeUserService()
    sent_messages = []

    async def fake_send_email(db, recipient, subject, content, template):
        sent_messages.append((recipient, subject, content, template))

    monkeypatch.setattr(auth_module, 'redis_client', fake_redis)
    monkeypatch.setattr(auth_module, 'user_dao', FakeUserDao(user))
    monkeypatch.setattr(auth_module, 'user_service', fake_user_service)
    monkeypatch.setattr(auth_module, 'send_auth_email', fake_send_email)
    return fake_redis, fake_user_service, sent_messages


def test_password_reset_code_is_one_time_and_resets_owned_user(monkeypatch):
    user = type('User', (), {'id': 7, 'email': 'user@example.com', 'username': 'user'})()
    fake_redis, fake_user_service, sent_messages = _install_fakes(monkeypatch, user)

    asyncio.run(auth_module.auth_service.send_password_reset_email_captcha(
        db=object(),
        obj=PasswordResetEmailCaptchaParam(email='USER@example.com'),
    ))
    assert len(sent_messages) == 1
    code = sent_messages[0][2]['code']
    reset_key = auth_module.auth_service._password_reset_key('user@example.com')
    assert fake_redis.hashes[reset_key]['code_hash'] != code

    asyncio.run(auth_module.auth_service.reset_password_with_email_captcha(
        db=object(),
        obj=PasswordResetParam(
            email='user@example.com',
            captcha=code,
            new_password='NewPass123',
            confirm_password='NewPass123',
        ),
    ))

    assert fake_user_service.calls == [(7, 'NewPass123')]
    assert auth_module.auth_service._password_reset_key('user@example.com') not in fake_redis.hashes

    with pytest.raises(errors.RequestError, match='验证码错误或已过期'):
        asyncio.run(auth_module.auth_service.reset_password_with_email_captcha(
            db=object(),
            obj=PasswordResetParam(
                email='user@example.com',
                captcha=code,
                new_password='OtherPass123',
                confirm_password='OtherPass123',
            ),
        ))


def test_password_reset_unknown_email_does_not_send_or_reveal_account(monkeypatch):
    fake_redis, _, sent_messages = _install_fakes(monkeypatch)

    asyncio.run(auth_module.auth_service.send_password_reset_email_captcha(
        db=object(),
        obj=PasswordResetEmailCaptchaParam(email='missing@example.com'),
    ))

    assert sent_messages == []
    assert auth_module.auth_service._password_reset_key('missing@example.com') in fake_redis.hashes


def test_password_reset_code_is_deleted_after_maximum_failed_attempts(monkeypatch):
    user = type('User', (), {'id': 9, 'email': 'user@example.com', 'username': 'user'})()
    fake_redis, _, _ = _install_fakes(monkeypatch, user)
    email = 'user@example.com'
    reset_key = auth_module.auth_service._password_reset_key(email)
    fake_redis.hashes[reset_key] = {
        'user_id': '9',
        'code_hash': auth_module.auth_service._password_reset_code_hash(email, '123456'),
        'attempts': '0',
    }

    for _ in range(auth_module.settings.PASSWORD_RESET_MAX_VERIFY_ATTEMPTS):
        with pytest.raises(errors.RequestError, match='验证码错误或已过期'):
            asyncio.run(auth_module.auth_service.reset_password_with_email_captcha(
                db=object(),
                obj=PasswordResetParam(
                    email=email,
                    captcha='654321',
                    new_password='NewPass123',
                    confirm_password='NewPass123',
                ),
            ))

    assert reset_key not in fake_redis.hashes


def test_password_reset_email_captcha_enforces_cooldown(monkeypatch):
    user = type('User', (), {'id': 11, 'email': 'user@example.com', 'username': 'user'})()
    _, _, sent_messages = _install_fakes(monkeypatch, user)
    request = PasswordResetEmailCaptchaParam(email='user@example.com')

    asyncio.run(auth_module.auth_service.send_password_reset_email_captcha(db=object(), obj=request))

    with pytest.raises(errors.RequestError, match='发送过于频繁'):
        asyncio.run(auth_module.auth_service.send_password_reset_email_captcha(db=object(), obj=request))
    assert len(sent_messages) == 1
