from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from core.ratelimit import rate_limit
from core.response import ok
from core.security import get_current_user
from db.session import get_db
from models.user import User
from modules.agent import copy_service, service
from modules.agent.schemas import AgentCopyBody, AgentSearchBody

router = APIRouter(prefix="/api/ai", tags=["agent"])

# 《03》4.4 ③：同一用户 10 秒内最多 3 次，超出 429 RATE_LIMITED
_AI_SEARCH_LIMIT = rate_limit("ai:search", limit=3, window_seconds=10)
_AI_COPY_LIMIT = rate_limit("ai:copy", limit=5, window_seconds=60)


@router.post("/search", dependencies=[Depends(_AI_SEARCH_LIMIT)])
def ai_search(
    body: AgentSearchBody,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    data = service.search(
        db,
        user_id=current.id,
        query=body.query,
        session_id=body.sessionId,
        page=body.page,
        page_size=body.pageSize,
        sort=body.sort,
    )
    return ok(data)


@router.post("/copy", dependencies=[Depends(_AI_COPY_LIMIT)])
def ai_copy(
    body: AgentCopyBody,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """一句话生成标题和描述草稿；只读，不落库。"""
    data = copy_service.generate_copy(
        db,
        text=body.text,
        category_id=body.category_id,
        campus_id=body.campus_id,
        attributes=body.attributes,
    )
    return ok(data)
