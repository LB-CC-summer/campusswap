from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from core.response import ok
from db.session import get_db
from models.category import Category

router = APIRouter(tags=["category"])


def _serialize(category: Category) -> dict:
    return {
        "id": category.id,
        "categoryId": category.id,
        "name": category.name,
        "parentId": category.parent_id,
        "sortNo": category.sort_no,
    }


@router.get("/api/categories")
@router.get("/api/category/list")
def list_categories(db: Session = Depends(get_db)):
    rows = (
        db.query(Category)
        .order_by(Category.parent_id, Category.sort_no)
        .all()
    )
    return ok([_serialize(c) for c in rows])
