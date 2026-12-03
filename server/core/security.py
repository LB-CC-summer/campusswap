from datetime import datetime, timedelta, timezone

from fastapi import Depends
from fastapi.security import APIKeyHeader
from jose import JWTError, jwt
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


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)


def create_token(user_id: int, role: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.jwt_expire_minutes
    )
    payload = {"sub": str(user_id), "role": role, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def get_current_user(
    authorization: str | None = Depends(authorization_header),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise BizError(401, "未登录或登录已过期", "UNAUTHORIZED")

    token = authorization[len("Bearer "):]
    try:
        payload = jwt.decode(
            token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
        )
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise BizError(401, "登录状态无效，请重新登录", "UNAUTHORIZED")

    user = db.get(User, user_id)
    if user is None or user.status != "active":
        raise BizError(401, "登录状态无效，请重新登录", "UNAUTHORIZED")
    return user
