"""认证与会话的单元测试。

被测对象：`core.security` 的密码哈希、口令校验、JWT 签发。
登录是唯一把匿名用户变成「本人」的入口，哈希与令牌两条链路任一失效，
后果不是报错而是越权，所以这里同时测「正确能过」和「伪造过不去」。
"""

from datetime import datetime, timedelta, timezone

import pytest
from jose import jwt

from config import settings
from core.security import create_token, hash_password, verify_password


# ---------------------------------------------------------------- 口令

def test_hash_is_not_plaintext():
    digest = hash_password("Passw0rd!")
    assert digest != "Passw0rd!"
    assert digest.startswith("$2")


def test_verify_accepts_correct_password():
    digest = hash_password("Passw0rd!")
    assert verify_password("Passw0rd!", digest) is True


def test_verify_rejects_wrong_password():
    digest = hash_password("Passw0rd!")
    assert verify_password("passw0rd!", digest) is False


def test_same_password_gets_different_salt():
    # 同一口令两次哈希结果必须不同，否则彩虹表可复用
    assert hash_password("Passw0rd!") != hash_password("Passw0rd!")


def test_verify_rejects_empty_password():
    digest = hash_password("Passw0rd!")
    assert verify_password("", digest) is False


# ---------------------------------------------------------------- 令牌

def test_token_carries_user_id_and_role():
    token = create_token(42, "user")
    payload = jwt.decode(
        token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
    )
    assert payload["sub"] == "42"
    assert payload["role"] == "user"


def test_token_has_expiry_in_the_future():
    token = create_token(7, "user")
    payload = jwt.decode(
        token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
    )
    expire = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
    assert expire > datetime.now(timezone.utc)


def test_token_signed_with_other_secret_is_rejected():
    forged = jwt.encode(
        {"sub": "1", "role": "admin", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        "not-the-real-secret",
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(Exception):
        jwt.decode(forged, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def test_expired_token_is_rejected():
    expired = jwt.encode(
        {"sub": "1", "role": "user", "exp": datetime.now(timezone.utc) - timedelta(seconds=1)},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(Exception):
        jwt.decode(expired, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
