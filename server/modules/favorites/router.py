"""收藏接口：POST /api/favorites、DELETE /api/favorites/{productId}、GET /api/favorites。

复用 favorite 表（不建新表）；重复收藏与重复取消幂等；未登录 401。
路径与前端 web/src/api/index.ts 已预留的一致，后端不另起路径。
"""

import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.response import BizError, ok
from core.security import get_current_user
from db.session import get_db
from models.campus import Campus
from models.category import Category
from models.favorite import Favorite
from models.product import Product, ProductImage
from models.user import User, UserProfile
from modules.products.router import _cover_map, _iso, _money, _seller_brief

router = APIRouter(tags=["favorites"])

# 可收藏/可见的商品状态：在售与已预订（详情页可见）
LISTABLE = ("on_sale", "reserved")


class FavoriteIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")
    product_id: int = Field(alias="productId")


def _now_utc_naive() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


@router.post("/api/favorites")
def add_favorite(
    body: FavoriteIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    product = db.get(Product, body.product_id)
    if product is None:
        raise BizError(404, "商品不存在", "PRODUCT_NOT_FOUND")
    # 他人草稿不可见，也不能被收藏
    if product.status == "draft" and product.seller_id != current_user.id:
        raise BizError(404, "商品不存在", "PRODUCT_NOT_FOUND")

    existing = (
        db.query(Favorite.id)
        .filter(Favorite.user_id == current_user.id, Favorite.product_id == product.id)
        .first()
    )
    if existing is None:
        db.add(
            Favorite(
                user_id=current_user.id,
                product_id=product.id,
                created_at=_now_utc_naive(),
            )
        )
        try:
            db.commit()
        except IntegrityError:
            # 并发重复收藏：唯一索引挡下，幂等返回成功
            db.rollback()
    return ok({"productId": product.id, "isFavorited": True}, msg="已收藏")


@router.delete("/api/favorites/{product_id}")
def remove_favorite(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    db.query(Favorite).filter(
        Favorite.user_id == current_user.id, Favorite.product_id == product_id
    ).delete(synchronize_session=False)
    db.commit()
    return ok({"productId": product_id, "isFavorited": False}, msg="已取消收藏")


@router.get("/api/favorites")
def list_favorites(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50, alias="pageSize"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    base = (
        db.query(Favorite, Product)
        .join(Product, Product.id == Favorite.product_id)
        .filter(
            Favorite.user_id == current_user.id,
            Product.status.in_(LISTABLE),
        )
    )
    total = base.count()
    rows = (
        base.order_by(Favorite.created_at.desc(), Favorite.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    products = [product for _, product in rows]
    ids = [p.id for p in products]
    covers = _cover_map(db, ids)
    campus_map = {
        c.id: c
        for c in db.query(Campus).filter(Campus.id.in_({p.campus_id for p in products})).all()
    } if products else {}
    category_map = {
        c.id: c
        for c in db.query(Category).filter(Category.id.in_({p.category_id for p in products})).all()
    } if products else {}
    seller_ids = {p.seller_id for p in products}
    seller_map = {
        u.id: u for u in db.query(User).filter(User.id.in_(seller_ids)).all()
    } if products else {}
    profile_map = {
        pr.user_id: pr
        for pr in db.query(UserProfile).filter(UserProfile.user_id.in_(seller_ids)).all()
    } if products else {}

    items = []
    for favorite, p in rows:
        campus = campus_map.get(p.campus_id)
        category = category_map.get(p.category_id)
        items.append(
            {
                "id": p.id,
                "productId": p.id,
                "title": p.title,
                "description": p.description,
                "price": _money(p.price),
                "coverUrl": covers.get(p.id),
                "status": p.status,
                "buyDisabled": p.status != "on_sale",
                "campusId": p.campus_id,
                "campusName": campus.short_name if campus else None,
                "campusShortName": campus.short_name if campus else None,
                "categoryId": p.category_id,
                "categoryName": category.name if category else None,
                "supportMail": bool(p.support_mail),
                "viewCount": p.view_count,
                "seller": _seller_brief(seller_map.get(p.seller_id), profile_map.get(p.seller_id)),
                "publishedAt": _iso(p.published_at),
                "isFavorited": True,
                "favoritedAt": _iso(favorite.created_at),
            }
        )

    return ok({"total": total, "page": page, "pageSize": page_size, "items": items, "list": items})
