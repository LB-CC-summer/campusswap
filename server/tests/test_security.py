"""认证与会话的单元测试（beta 补至 30 条）。

被测对象：`core.security` 的口令哈希、口令校验、JWT 签发、令牌解析、
登录态校验与角色门禁。

登录是唯一把匿名用户变成「本人」的入口。哈希与令牌两条链路任一失效，
后果不是报错而是越权——所以每条「正确能过」都配一条「伪造过不去」。
beta 新增的重点是三处收口：`exp` 必须存在、禁用账号返回 403
`ACCOUNT_DISABLED`、角色以数据库为准而不看令牌。
"""

from datetime import datetime, timedelta, timezone

import pytest
from jose import jwt

from config import settings
from core.response import BizError
from core.security import (
    create_token,
    decode_token,
    get_current_user,
    get_optional_user,
    hash_password,
    require_roles,
    user_id_from_payload,
    verify_password,
)


class FakeUser:
    """只带鉴权用得上的三个字段，不碰 ORM。"""

    def __init__(self, user_id: int, role: str = "user", status: str = "active"):
        self.id = user_id
        self.role = role
        self.status = status


class FakeDB:
    """替身 Session：`get_current_user` 只用到 `db.get(Model, id)`。"""

    def __init__(self, *users: FakeUser):
        self._users = {user.id: user for user in users}

    def get(self, _model, key):
        return self._users.get(key)


def _raw_token(payload: dict, secret: str | None = None, algorithm: str | None = None) -> str:
    return jwt.encode(
        payload,
        secret or settings.jwt_secret,
        algorithm=algorithm or settings.jwt_algorithm,
    )


def _exp(minutes: float) -> datetime:
    return datetime.now(timezone.utc) + timedelta(minutes=minutes)


def _assert_401(exc_info, biz_code: str = "UNAUTHORIZED") -> None:
    err = exc_info.value
    assert isinstance(err, BizError)
    assert err.status == 401
    assert err.biz_code == biz_code


# ---------------------------------------------------------------- 口令（6 条）

def test_hash_is_not_plaintext():
    digest = hash_password("Passw0rd!")
    assert digest != "Passw0rd!"
    assert digest.startswith("$2")


def test_hash_is_bcrypt_cost_default():
    # 成本因子写在 $2b$12$ 前缀里；调低会让暴力破解成本下降，测试守住这行
    digest = hash_password("Passw0rd!")
    assert digest.split("$")[2] == "12"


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


# ---------------------------------------------------------------- 签发（5 条）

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


def test_token_expiry_honours_settings_default():
    token = create_token(7, "user")
    payload = jwt.decode(
        token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
    )
    expire = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
    expected = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    assert abs((expire - expected).total_seconds()) < 5


def test_token_expiry_can_be_overridden():
    # 短会话（如后台）可以传更小的有效期，不必改全局配置
    token = create_token(7, "user", expires_minutes=5)
    payload = jwt.decode(
        token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
    )
    expire = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
    assert expire - datetime.now(timezone.utc) < timedelta(minutes=6)


def test_token_payload_carries_nothing_sensitive():
    token = create_token(42, "user")
    payload = jwt.decode(
        token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
    )
    # 载荷只是 base64，不是加密：邮箱、密码哈希这类字段绝不能进去
    assert set(payload.keys()) == {"sub", "role", "exp"}


# ---------------------------------------------------------------- 解析（8 条）

def test_decode_accepts_valid_token():
    payload = decode_token(create_token(3, "admin"))
    assert payload["sub"] == "3"
    assert payload["role"] == "admin"


def test_decode_rejects_token_signed_with_other_secret():
    forged = _raw_token({"sub": "1", "role": "admin", "exp": _exp(5)}, secret="not-the-real-secret")
    with pytest.raises(BizError) as exc_info:
        decode_token(forged)
    _assert_401(exc_info)


def test_decode_rejects_expired_token():
    expired = _raw_token({"sub": "1", "role": "user", "exp": _exp(-5)})
    with pytest.raises(BizError) as exc_info:
        decode_token(expired)
    _assert_401(exc_info)


def test_expired_message_asks_user_to_relogin():
    expired = _raw_token({"sub": "1", "role": "user", "exp": _exp(-5)})
    with pytest.raises(BizError) as exc_info:
        decode_token(expired)
    assert "过期" in exc_info.value.msg


def test_decode_rejects_token_without_exp():
    # alpha 的口子：不带 exp 的令牌 jose 不校验过期，等于永不过期
    no_exp = _raw_token({"sub": "1", "role": "user"})
    with pytest.raises(BizError) as exc_info:
        decode_token(no_exp)
    _assert_401(exc_info)


def test_decode_rejects_other_algorithm():
    # 用 HS512 签、只允许 HS256 验，防算法混用
    wrong_algo = _raw_token(
        {"sub": "1", "role": "user", "exp": _exp(5)}, algorithm="HS512"
    )
    with pytest.raises(BizError) as exc_info:
        decode_token(wrong_algo)
    _assert_401(exc_info)


def test_decode_rejects_tampered_payload():
    token = create_token(1, "user")
    header, _payload, signature = token.split(".")
    # 改 sub 为 2、role 为 admin，沿用原来的签名
    forged_body = _raw_token({"sub": "2", "role": "admin", "exp": _exp(5)}).split(".")[1]
    tampered = f"{header}.{forged_body}.{signature}"
    with pytest.raises(BizError) as exc_info:
        decode_token(tampered)
    _assert_401(exc_info)


def test_decode_rejects_garbage_string():
    with pytest.raises(BizError) as exc_info:
        decode_token("not-a-jwt")
    _assert_401(exc_info)


# ---------------------------------------------------------------- 载荷取 id（4 条）

def test_user_id_is_parsed_from_string_sub():
    assert user_id_from_payload({"sub": "42"}) == 42


def test_user_id_rejects_missing_sub():
    with pytest.raises(BizError) as exc_info:
        user_id_from_payload({"role": "user"})
    _assert_401(exc_info)


def test_user_id_rejects_non_numeric_sub():
    with pytest.raises(BizError) as exc_info:
        user_id_from_payload({"sub": "abc"})
    _assert_401(exc_info)


def test_user_id_rejects_negative_sub():
    with pytest.raises(BizError) as exc_info:
        user_id_from_payload({"sub": "-1"})
    _assert_401(exc_info)


# ---------------------------------------------------------------- 入站校验（7 条）

def test_current_user_accepts_valid_bearer():
    token = create_token(1, "user")
    user = get_current_user(f"Bearer {token}", FakeDB(FakeUser(1)))
    assert user.id == 1


def test_current_user_accepts_lowercase_scheme():
    # HTTP 头的 scheme 不区分大小写，浏览器/脚本都可能发小写
    token = create_token(1, "user")
    user = get_current_user(f"bearer {token}", FakeDB(FakeUser(1)))
    assert user.id == 1


def test_current_user_rejects_missing_header():
    with pytest.raises(BizError) as exc_info:
        get_current_user(None, FakeDB(FakeUser(1)))
    _assert_401(exc_info)


def test_current_user_rejects_wrong_scheme():
    token = create_token(1, "user")
    with pytest.raises(BizError) as exc_info:
        get_current_user(f"Token {token}", FakeDB(FakeUser(1)))
    _assert_401(exc_info)


def test_current_user_rejects_scheme_without_space():
    token = create_token(1, "user")
    with pytest.raises(BizError) as exc_info:
        get_current_user(f"Bearer{token}", FakeDB(FakeUser(1)))
    _assert_401(exc_info)


def test_current_user_rejects_deleted_account():
    token = create_token(99, "user")
    with pytest.raises(BizError) as exc_info:
        get_current_user(f"Bearer {token}", FakeDB(FakeUser(1)))
    _assert_401(exc_info)


def test_current_user_rejects_disabled_account_with_403():
    # 不收口时这里返回 401，前端只会把人踢回登录页，提示不出「已禁用」
    token = create_token(2, "user")
    with pytest.raises(BizError) as exc_info:
        get_current_user(f"Bearer {token}", FakeDB(FakeUser(2, status="disabled")))
    err = exc_info.value
    assert err.status == 403
    assert err.biz_code == "ACCOUNT_DISABLED"


# ---------------------------------------------------------------- 可选身份（2 条）

def test_optional_user_returns_none_for_anonymous():
    assert get_optional_user(None, FakeDB(FakeUser(1))) is None


def test_optional_user_returns_none_for_bad_token():
    assert get_optional_user("Bearer garbage", FakeDB(FakeUser(1))) is None


# ---------------------------------------------------------------- 角色门禁（3 条）

def test_require_roles_allows_matching_role():
    dependency = require_roles("admin", "super_admin")
    assert dependency(current=FakeUser(1, role="admin")).id == 1


def test_require_roles_rejects_other_role_with_403():
    dependency = require_roles("admin", "super_admin")
    with pytest.raises(BizError) as exc_info:
        dependency(current=FakeUser(1, role="user"))
    err = exc_info.value
    assert err.status == 403
    assert err.biz_code == "NO_PERMISSION"


def test_require_roles_allows_second_named_role():
    dependency = require_roles("admin", "super_admin")
    assert dependency(current=FakeUser(1, role="super_admin")).id == 1
