from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from core.response import ok
from core.security import get_current_user
from db.session import get_db
from models.user import User
from modules.agent import service
from modules.agent.schemas import AgentSearchBody

router = APIRouter(prefix="/api/ai", tags=["agent"])


@router.post("/search")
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
