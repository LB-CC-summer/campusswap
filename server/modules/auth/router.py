import datetime
import re

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from core.response import BizError, ok
from core.security import create_token, hash_password, verify_password
from db.session import get_db
from models.campus import Campus
from models.user import User, UserProfile
from modules.auth.schemas import LoginBody, RegisterBody

router = APIRouter(prefix="/api/auth", tags=["auth"])

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _public_user(user: User, profile: UserProfile | None) -> dict:
    return {
        "userId": user.id,
        "nickname": user.nickname,
        "campusId": profile.campus_id if profile else None,
        "role": user.role,
        "verifiedStatus": profile.verified_status if profile else "none",
    }


@router.post("/register")
def register(body: RegisterBody, db: Session = Depends(get_db)):
    if not EMAIL_RE.match(body.account):
        raise BizError(400, "邮箱格式不合法", "INVALID_PARAM")

    campus = db.get(Campus, body.campusId)
    if campus is None or not campus.is_enabled:
        raise BizError(400, "校区不存在或已停用", "CAMPUS_DISABLED")

    if db.query(User).filter(User.email == body.account).first():
        raise BizError(409, "该邮箱已注册", "ACCOUNT_EXISTS")

    user = User(
        email=body.account,
        password_hash=hash_password(body.password),
        nickname=body.nickname,
        role="user",
        status="active",
    )
    user.profile = UserProfile(
        campus_id=body.campusId,
        verified_status="none",
        allow_contact=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return ok(
        {
            "userId": user.id,
            "nickname": user.nickname,
            "campusId": user.profile.campus_id,
            "role": user.role,
        }
    )


@router.post("/login")
def login(body: LoginBody, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.account).first()
    if user is None or not verify_password(body.password, user.password_hash):
        raise BizError(401, "账号或密码错误", "UNAUTHORIZED")

    if user.status != "active":
        raise BizError(403, "账号已禁用，请联系管理员", "ACCOUNT_DISABLED")

    user.last_login_at = datetime.datetime.now()
    db.commit()

    token = create_token(user.id, user.role)
    return ok({"token": token, "user": _public_user(user, user.profile)})
