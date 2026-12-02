from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from core.response import ok
from db.session import get_db
from models.campus import Campus

router = APIRouter(tags=["campus"])


def _serialize(campus: Campus) -> dict:
    return {
        "id": campus.id,
        "campusId": campus.id,
        "name": campus.name,
        "shortName": campus.short_name,
        "city": campus.city,
        "isCrossCity": bool(campus.is_cross_city),
        "sortNo": campus.sort_no,
    }


@router.get("/api/campuses")
@router.get("/api/campus/list")
def list_campuses(db: Session = Depends(get_db)):
    rows = (
        db.query(Campus)
        .filter(Campus.is_enabled.is_(True))
        .order_by(Campus.sort_no)
        .all()
    )
    return ok([_serialize(c) for c in rows])
