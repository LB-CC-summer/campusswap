"""口令哈希、JWT 签发与登录态校验。

beta 收口点（原 alpha 版有三处松口）：

1. 令牌里的 `exp` 不是必须的——伪造一个不带 `exp` 的令牌，jose 不校验过期，
   等于永不过期。现在 decode 时强制 `require_exp`。
2. 账号被禁用时返回 401 `UNAUTHORIZED`，前端只会当「没登录」把人踢回登录页，
   提示不出「已禁用」。按《03》2.3 的错误码表改为 403 `ACCOUNT_DISABLED`。
3. 角色以数据库为准，不信令牌里的 `role`：令牌签发后账号被降权，
   令牌里的旧角色不能继续用。

越权分支统一走这里：`get_current_user` 只管「是谁」，`require_roles` 管
「能不能做」，业务侧再按资源归属判断（商品域、交易域的 403 由各自模块抛）。
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends
from fastapi.security import APIKeyHeader
from jose import ExpiredSignatureError, JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from config import settings
from core.response import BizError
from db.session import get_db
from models.user import User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

authorization_header = APIKeyHeader(
    name="Authorization",
    scheme_name="Bearer",
    auto_error=False,
)

# require_exp：没有 exp 的令牌直接判非法，不给「永不过期」留口子。
# verify_aud=False：本项目不签 aud，开着会让所有令牌因缺 aud 被拒。
_DECODE_OPTIONS = {"require_exp": True, "verify_aud": False}


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)


def create_token(
    user_id: int,
    role: str,
    expires_minutes: Optional[int] = None,
) -> str:
    """签发访问令牌，载荷只有 sub（用户 id）、role、exp。"""
    minutes = settings.jwt_expire_minutes if expires_minutes is None else expires_minutes
    expire = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    payload = {"sub": str(user_id), "role": role, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    """校验签名、算法与有效期，返回载荷；失败一律按登录态失效抛 401。"""
    try:
        return jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options=_DECODE_OPTIONS,
        )
    except ExpiredSignatureError:
        # 过期与伪造分开提示：一个让用户重新登录就好，另一个是异常
        raise BizError(401, "登录已过期，请重新登录", "UNAUTHORIZED")
    except JWTError:
        raise BizError(401, "登录状态无效，请重新登录", "UNAUTHORIZED")


def user_id_from_payload(payload: dict) -> int:
    """从载荷取用户 id。sub 缺失、非数字、非正数都按令牌非法处理。"""
    sub = payload.get("sub") if isinstance(payload, dict) else None
    if sub is None or isinstance(sub, bool):
        raise BizError(401, "登录状态无效，请重新登录", "UNAUTHORIZED")
    try:
        user_id = int(sub)
    except (TypeError, ValueError):
        raise BizError(401, "登录状态无效，请重新登录", "UNAUTHORIZED")
    if user_id <= 0:
        raise BizError(401, "登录状态无效，请重新登录", "UNAUTHORIZED")
    return user_id


def _read_bearer(authorization: Optional[str]) -> Optional[str]:
    """从 Authorization 头取令牌，不合法返回 None。

    拆两段再比 scheme，而不是 `startswith("Bearer ")`：
    后者会漏掉 `bearer xxx`（HTTP 头里的 scheme 不区分大小写），
    也会把 `BearerXXX` 这种没有空格的写法当成合法。
    """
    if not authorization:
        return None
    parts = authorization.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


def get_current_user(
    authorization: Optional[str] = Depends(authorization_header),
    db: Session = Depends(get_db),
) -> User:
    """受保护接口的统一入口：必须带有效令牌，且账号处于 active。"""
    token = _read_bearer(authorization)
    if token is None:
        raise BizError(401, "未登录或登录已过期", "UNAUTHORIZED")

    user_id = user_id_from_payload(decode_token(token))

    user = db.get(User, user_id)
    if user is None:
        # 令牌签发后被删号：当作登录态失效，不暴露「这个 id 存在过」
        raise BizError(401, "登录状态无效，请重新登录", "UNAUTHORIZED")
    if user.status != "active":
        raise BizError(403, "账号已禁用，请联系管理员", "ACCOUNT_DISABLED")
    return user


def get_optional_user(
    authorization: Optional[str] = Depends(authorization_header),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """公开接口里的「有令牌就带上身份」：令牌无效按匿名处理，不抛错。

    用于商品详情、列表这类匿名可看、登录后能多看到「能否购买」的接口。
    """
    try:
        return get_current_user(authorization, db)
    except BizError:
        return None


def require_roles(*roles: str):
    """角色门禁依赖工厂。

        @router.get("/api/admin/users",
                    dependencies=[Depends(require_roles("admin", "super_admin"))])

    角色取数据库里的值（`get_current_user` 已按库内状态校验），不看令牌。
    """

    def dependency(current: User = Depends(get_current_user)) -> User:
        if current.role not in roles:
            raise BizError(403, "无该操作的权限", "NO_PERMISSION")
        return current

    return dependency
