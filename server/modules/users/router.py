from fastapi import APIRouter, Depends

from core.response import ok
from core.security import get_current_user
from models.user import User

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/me")
def me(current: User = Depends(get_current_user)):
    profile = current.profile
    return ok(
        {
            "userId": current.id,
            "email": current.email,
            "nickname": current.nickname,
            "avatarUrl": current.avatar_url,
            "campusId": profile.campus_id if profile else None,
            "role": current.role,
            "verifiedStatus": profile.verified_status if profile else "none",
            "allowContact": profile.allow_contact if profile else True,
        }
    )
