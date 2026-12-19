"""商品域接口：创建草稿 / 直接发布 / 草稿转在售 / 列表 / 详情。

契约：docs/03《核心接口设计说明书》4.2、4.3、4.11，字段以前端
`web/src/types/api.ts`（v1.6 冻结版）为准。为兼容两套历史口径，
列表项同时给 `id` 与 `productId`，分页同时给 `items` 与 `list`。
"""

import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import APIRouter, Depends, Header, Query
from jose import JWTError, jwt
from sqlalchemy import func, or_, update
from sqlalchemy.orm import Session

from config import settings
from core.privacy import contains_contact
from core.ratelimit import rate_limit
from core.response import BizError, ok
from core.security import get_current_user
from db.session import get_db
from models.campus import Campus
from models.favorite import Favorite
from models.category import Category
from models.product import Product, ProductImage
from models.user import User, UserProfile
from modules.products.condition import normalize as normalize_condition
from modules.products.condition import normalize_attributes
from modules.products.pricing import suggest as suggest_price
from modules.products.schemas import CreateProductIn, ListingDraftIn, ProductPatchIn

router = APIRouter(tags=["products"])

CST = datetime.timezone(datetime.timedelta(hours=8))
LISTABLE = ("on_sale", "reserved")


# ---------------------------------------------------------------- 小工具
def _now_utc_naive() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


def _money(value: Decimal | None) -> str:
    return f"{(value or Decimal('0')):.2f}"


def _iso(value: datetime.datetime | None) -> str | None:
    if value is None:
        return None
    return (
        value.replace(tzinfo=datetime.timezone.utc)
        .astimezone(CST)
        .isoformat(timespec="milliseconds")
    )


def _parse_price(raw: Any) -> Decimal:
    try:
        price = Decimal(str(raw))
    except (InvalidOperation, TypeError, ValueError):
        raise BizError(400, "价格格式不合法", "INVALID_PARAM")
    if price < 0 or price > Decimal("99999999.99"):
        raise BizError(400, "价格超出范围", "INVALID_PARAM")
    return price.quantize(Decimal("0.01"))


def _guard_contact(*texts: str | None) -> None:
    if contains_contact(*texts):
        raise BizError(400, "请勿在标题或描述中填写联系方式", "INVALID_PARAM")


def _image_urls(raw: list[Any] | None) -> list[str]:
    """兼容 ['url'] 与 [{url, sortNo}] 两种写法。"""
    urls: list[str] = []
    for item in raw or []:
        if isinstance(item, str):
            urls.append(item)
        elif isinstance(item, dict) and item.get("url"):
            urls.append(str(item["url"]))
    return urls


def _delivery_modes(product: Product, campus: Campus | None) -> list[str]:
    if not product.support_mail:
        return ["meetup"]
    if campus is not None and campus.is_cross_city:
        return ["mail"]
    return ["meetup", "mail"]


def _missing_fields(product: Product) -> list[str]:
    missing: list[str] = []
    attrs = product.attributes or {}
    has_condition = any(
        key in attrs for key in ("成色", "condition", "condition_description")
    )
    if not has_condition:
        missing.append("成色")
    if not product.images:
        missing.append("实拍图")
    if not (product.description or "").strip():
        missing.append("描述")
    return missing


def get_optional_user(
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> User | None:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    try:
        payload = jwt.decode(
            authorization[len("Bearer "):],
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        user = db.get(User, int(payload.get("sub")))
    except (JWTError, TypeError, ValueError):
        return None
    return user if user is not None and user.status == "active" else None


def _campus_brief(campus: Campus | None) -> dict:
    if campus is None:
        return {}
    return {
        "id": campus.id,
        "name": campus.name,
        "shortName": campus.short_name,
        "city": campus.city,
        "isCrossCity": bool(campus.is_cross_city),
        "sortNo": campus.sort_no,
        "enabled": bool(campus.is_enabled),
    }


def _seller_brief(user: User | None, profile: UserProfile | None) -> dict:
    return {
        "id": user.id if user else None,
        "sellerId": user.id if user else None,
        "nickname": user.nickname if user else None,
        "avatarUrl": user.avatar_url if user else None,
        "verified": bool(profile and profile.verified_status == "verified"),
        "verifiedStatus": profile.verified_status if profile else "none",
    }


def _cover_map(db: Session, product_ids: list[int]) -> dict[int, str]:
    if not product_ids:
        return {}
    rows = (
        db.query(ProductImage)
        .filter(ProductImage.product_id.in_(product_ids))
        .order_by(ProductImage.product_id, ProductImage.sort_no, ProductImage.id)
        .all()
    )
    covers: dict[int, str] = {}
    for row in rows:
        covers.setdefault(row.product_id, row.url)
    return covers


def _detail_payload(db: Session, product: Product, current_user: User | None) -> dict:
    campus = db.get(Campus, product.campus_id)
    category = db.get(Category, product.category_id)
    seller = db.get(User, product.seller_id)
    profile = db.get(UserProfile, product.seller_id) if seller else None
    is_owner = bool(current_user and current_user.id == product.seller_id)
    is_favorited = False
    if current_user is not None:
        is_favorited = (
            db.query(Favorite.id)
            .filter(
                Favorite.user_id == current_user.id,
                Favorite.product_id == product.id,
            )
            .first()
            is not None
        )

    return {
        "id": product.id,
        "productId": product.id,
        "title": product.title,
        "description": product.description,
        "price": _money(product.price),
        "status": product.status,
        "buyDisabled": product.status != "on_sale",
        "campusId": product.campus_id,
        "campusName": campus.short_name if campus else None,
        "campusShortName": campus.short_name if campus else None,
        "campus": _campus_brief(campus),
        "categoryId": product.category_id,
        "categoryName": category.name if category else None,
        "category": {"id": product.category_id, "name": category.name if category else None},
        "supportMail": bool(product.support_mail),
        "deliveryModes": _delivery_modes(product, campus),
        "viewCount": product.view_count,
        "seller": _seller_brief(seller, profile),
        "images": [
            {"id": img.id, "url": img.url, "sortNo": img.sort_no}
            for img in sorted(product.images, key=lambda i: (i.sort_no, i.id))
        ],
        "attributes": product.attributes or {},
        "missingFields": _missing_fields(product),
        "isFavorited": is_favorited,
        "isOwner": is_owner,
        "canContact": bool(
            current_user is not None and not is_owner and product.status in LISTABLE
        ),
        "publishedAt": _iso(product.published_at),
        "createdAt": _iso(product.created_at),
        "updatedAt": _iso(product.updated_at),
    }


# ---------------------------------------------------------------- 列表
@router.get("/api/product/list")
@router.get("/api/products")
def list_products(
    campus_id: int | None = Query(default=None, alias="campusId"),
    category_id: int | None = Query(default=None, alias="categoryId"),
    price_min: str | None = Query(default=None, alias="priceMin"),
    price_max: str | None = Query(default=None, alias="priceMax"),
    keyword: str | None = Query(default=None, max_length=50),
    status: str | None = Query(default=None),
    support_mail: bool | None = Query(default=None, alias="supportMail"),
    sort: str = Query(default="latest"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50, alias="pageSize"),
    db: Session = Depends(get_db),
):
    # 前端「不限校区」会传 null 或直接省略，这里不再强制
    if status is None:
        statuses = LISTABLE
    elif status in LISTABLE:
        statuses = (status,)
    else:
        raise BizError(400, "status 只能是 on_sale 或 reserved", "INVALID_PARAM")

    query = db.query(Product).filter(
        Product.status.in_(statuses),
        Product.published_at.is_not(None),
    )
    if campus_id is not None:
        query = query.filter(Product.campus_id == campus_id)
    if category_id is not None:
        # 类目口径（03 文档）：父类目带上一级子类，叶子类目精确匹配，不存在返 404。
        # 类目树只有两层，不做递归。
        category = db.get(Category, category_id)
        if category is None:
            raise BizError(404, "类目不存在", "NOT_FOUND")
        child_ids = [
            row[0]
            for row in db.query(Category.id)
            .filter(Category.parent_id == category_id)
            .all()
        ]
        query = query.filter(Product.category_id.in_([category_id, *child_ids]))
    if support_mail is not None:
        query = query.filter(Product.support_mail.is_(support_mail))
    if price_min:
        query = query.filter(Product.price >= _parse_price(price_min))
    if price_max:
        query = query.filter(Product.price <= _parse_price(price_max))
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(or_(Product.title.like(like), Product.description.like(like)))

    total = query.count()

    order = {
        "price_asc": (Product.price.asc(), Product.id.desc()),
        "price_desc": (Product.price.desc(), Product.id.desc()),
        "popular": (Product.view_count.desc(), Product.id.desc()),
    }.get(sort, (Product.published_at.desc(), Product.id.desc()))

    rows = query.order_by(*order).offset((page - 1) * page_size).limit(page_size).all()

    ids = [p.id for p in rows]
    covers = _cover_map(db, ids)
    campus_map = {
        c.id: c
        for c in db.query(Campus)
        .filter(Campus.id.in_({p.campus_id for p in rows}))
        .all()
    } if rows else {}
    category_map = {
        c.id: c
        for c in db.query(Category)
        .filter(Category.id.in_({p.category_id for p in rows}))
        .all()
    } if rows else {}
    seller_ids = {p.seller_id for p in rows}
    seller_map = {
        u.id: u for u in db.query(User).filter(User.id.in_(seller_ids)).all()
    } if rows else {}
    profile_map = {
        pr.user_id: pr
        for pr in db.query(UserProfile).filter(UserProfile.user_id.in_(seller_ids)).all()
    } if rows else {}

    items = []
    for p in rows:
        campus = campus_map.get(p.campus_id)
        category = category_map.get(p.category_id)
        items.append(
            {
                "id": p.id,
                "productId": p.id,
                "title": p.title,
                "price": _money(p.price),
                "coverUrl": covers.get(p.id),
                "status": p.status,
                "campusId": p.campus_id,
                "campusName": campus.short_name if campus else None,
                "campusShortName": campus.short_name if campus else None,
                "categoryId": p.category_id,
                "categoryName": category.name if category else None,
                "supportMail": bool(p.support_mail),
                "buyDisabled": p.status != "on_sale",
                "viewCount": p.view_count,
                "seller": _seller_brief(seller_map.get(p.seller_id), profile_map.get(p.seller_id)),
                "publishedAt": _iso(p.published_at),
            }
        )

    payload = {"total": total, "page": page, "pageSize": page_size, "items": items, "list": items}
    return ok(payload)


# ---------------------------------------------------------------- 定价建议
# 单用户 60 次/分钟，超出 429 RATE_LIMITED（见 docs/beta/api-pricing-copy.md 第四节）
_PRICING_LIMIT = rate_limit("pricing:suggest", 60, 60)


@router.get("/api/products/pricing-suggest", dependencies=[Depends(_PRICING_LIMIT)])
def pricing_suggest(
    category_id: int = Query(alias="categoryId"),
    campus_id: int = Query(alias="campusId"),
    condition: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """同类价格分布 → 建议价；样本不足返回 200 + suggested=null，不报错。"""
    category = db.get(Category, category_id)
    if category is None or category.parent_id is None:
        raise BizError(400, "categoryId 须为二级类目", "INVALID_PARAM")

    campus = db.get(Campus, campus_id)
    if campus is None or not campus.is_enabled:
        raise BizError(400, "校区不存在或已停用", "CAMPUS_DISABLED")

    normalized = None
    if condition:
        normalized = normalize_condition(condition)
        if normalized is None:
            raise BizError(400, "condition 不在六档之内", "INVALID_PARAM")

    return ok(
        suggest_price(
            db, category_id=category_id, campus_id=campus_id, condition=normalized
        )
    )


# ---------------------------------------------------------------- 我的发布
@router.get("/api/products/mine")
def my_products(
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50, alias="pageSize"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """我的发布：只返回当前用户的 draft / on_sale，按更新时间倒序。"""
    allowed = ("draft", "on_sale")
    query = db.query(Product).filter(Product.seller_id == current_user.id)
    if status:
        if status not in allowed:
            raise BizError(400, "status 参数不合法", "INVALID_PARAM")
        query = query.filter(Product.status == status)
    else:
        query = query.filter(Product.status.in_(allowed))

    total = query.count()
    rows = (
        query.order_by(Product.updated_at.desc(), Product.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    ids = [p.id for p in rows]
    covers = _cover_map(db, ids)
    campus_map = {
        c.id: c
        for c in db.query(Campus).filter(Campus.id.in_({p.campus_id for p in rows})).all()
    } if rows else {}
    category_map = {
        c.id: c
        for c in db.query(Category).filter(Category.id.in_({p.category_id for p in rows})).all()
    } if rows else {}
    seller_ids = {p.seller_id for p in rows}
    seller_map = {
        u.id: u for u in db.query(User).filter(User.id.in_(seller_ids)).all()
    } if rows else {}
    profile_map = {
        pr.user_id: pr
        for pr in db.query(UserProfile).filter(UserProfile.user_id.in_(seller_ids)).all()
    } if rows else {}

    items = []
    for p in rows:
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
                "createdAt": _iso(p.created_at),
                "updatedAt": _iso(p.updated_at),
            }
        )

    return ok({"total": total, "page": page, "pageSize": page_size, "items": items, "list": items})


# ---------------------------------------------------------------- 详情
@router.get("/api/product/{product_id}")
@router.get("/api/products/{product_id}")
def get_product(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_user),
):
    product = db.get(Product, product_id)
    if product is None:
        raise BizError(404, "商品不存在", "PRODUCT_NOT_FOUND")
    if product.status == "draft" and (
        current_user is None or current_user.id != product.seller_id
    ):
        raise BizError(404, "商品不存在", "PRODUCT_NOT_FOUND")

    db.execute(
        update(Product)
        .where(Product.id == product.id)
        .values(view_count=Product.view_count + 1)
    )
    db.commit()
    product.view_count = (product.view_count or 0) + 1

    return ok(_detail_payload(db, product, current_user))


# ---------------------------------------------------------------- 发布 / 草稿
def _create_product(
    db: Session,
    current_user: User,
    *,
    title: str,
    description: str | None,
    price_raw: Any,
    category_id: int,
    campus_id: int,
    support_mail: bool,
    attributes: dict | None,
    images: list[str],
    status: str,
) -> Product:
    campus = db.get(Campus, campus_id)
    if campus is None or not campus.is_enabled:
        raise BizError(400, "校区不存在或已停用", "CAMPUS_DISABLED")
    if db.get(Category, category_id) is None:
        raise BizError(404, "类目不存在", "NOT_FOUND")
    _guard_contact(title, description)

    publish_now = status == "on_sale"
    if publish_now and not images:
        raise BizError(400, "发布需要至少 1 张图片", "INVALID_PARAM")

    product = Product(
        seller_id=current_user.id,
        category_id=category_id,
        campus_id=campus_id,
        title=title.strip(),
        description=(description or "").strip() or None,
        price=_parse_price(price_raw),
        support_mail=support_mail,
        status="on_sale" if publish_now else "draft",
        attributes=normalize_attributes(attributes),
        view_count=0,
        published_at=_now_utc_naive() if publish_now else None,
    )
    db.add(product)
    db.flush()
    for index, url in enumerate(images):
        db.add(ProductImage(product_id=product.id, url=url, sort_no=index))
    db.commit()
    db.refresh(product)
    return product


@router.post("/api/listing-drafts")
def create_listing_draft(
    body: ListingDraftIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    product = _create_product(
        db,
        current_user,
        title=body.title,
        description=body.description,
        price_raw=body.price,
        category_id=body.category_id,
        campus_id=body.campus_id,
        support_mail=body.support_mail,
        attributes=body.attributes,
        images=body.images,
        status=body.status,
    )
    return ok(
        {
            "productId": product.id,
            "id": product.id,
            "status": product.status,
            "publishedAt": _iso(product.published_at),
        },
        msg="发布成功" if product.status == "on_sale" else "草稿已保存",
    )


@router.post("/api/products")
def create_product(
    body: CreateProductIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """发布页直接建商品：默认直接上架，返回完整详情供页面跳转。"""
    product = _create_product(
        db,
        current_user,
        title=body.title,
        description=body.description,
        price_raw=body.price,
        category_id=body.category_id,
        campus_id=body.campus_id,
        support_mail=body.support_mail,
        attributes=body.attributes,
        images=_image_urls(body.images),
        status=body.status,
    )
    return ok(_detail_payload(db, product, current_user), msg="发布成功")


# ---------------------------------------------------------------- 编辑 / 上架
@router.patch("/api/products/{product_id}")
def update_product(
    product_id: int,
    body: ProductPatchIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    product = db.get(Product, product_id)
    if product is None:
        raise BizError(404, "商品不存在", "PRODUCT_NOT_FOUND")
    if product.seller_id != current_user.id:
        raise BizError(403, "无权修改他人发布的商品", "NO_PERMISSION")

    fields = body.model_dump(exclude_unset=True)
    target_status = fields.pop("status", None)
    image_urls = fields.pop("images", None)

    if fields or image_urls is not None:
        if product.status != "draft":
            raise BizError(409, "商品当前状态不允许编辑", "INVALID_STATE")

        if fields.get("title") is not None:
            product.title = fields["title"].strip()
        if fields.get("description") is not None:
            product.description = fields["description"].strip() or None
        if fields.get("price") is not None:
            product.price = _parse_price(fields["price"])
        if fields.get("category_id") is not None:
            if db.get(Category, fields["category_id"]) is None:
                raise BizError(404, "类目不存在", "NOT_FOUND")
            product.category_id = fields["category_id"]
        if fields.get("campus_id") is not None:
            campus = db.get(Campus, fields["campus_id"])
            if campus is None or not campus.is_enabled:
                raise BizError(400, "校区不存在或已停用", "CAMPUS_DISABLED")
            product.campus_id = fields["campus_id"]
        if fields.get("support_mail") is not None:
            product.support_mail = fields["support_mail"]
        if fields.get("attributes") is not None:
            product.attributes = normalize_attributes(fields["attributes"])

        _guard_contact(product.title, product.description)

        if image_urls is not None:
            urls = _image_urls(image_urls)
            db.query(ProductImage).filter(
                ProductImage.product_id == product.id
            ).delete(synchronize_session=False)
            for index, url in enumerate(urls):
                db.add(ProductImage(product_id=product.id, url=url, sort_no=index))
            db.flush()
            db.refresh(product)

    if target_status in (None, "draft"):
        db.commit()
        return ok(_detail_payload(db, product, current_user), msg="已保存")

    if target_status == "removed":
        # 卖家下架：《07》P3，只允许 on_sale → removed（终态，不可逆）。
        # draft / reserved / sold / removed 一律拒绝——reserved 须先取消交易，
        # 否则会出现「商品已下架、交易仍 confirmed」的悬空态（《01》3.7 联动规则）。
        # 与上架分支同样用带前置状态的原子 UPDATE，并发下不会把已被锁定的商品下架。
        if product.status != "on_sale":
            raise BizError(409, "只有在售商品可以下架", "INVALID_STATE")
        result = db.execute(
            update(Product)
            .where(
                Product.id == product.id,
                Product.seller_id == current_user.id,
                Product.status == "on_sale",
            )
            .values(status="removed")
        )
        if result.rowcount == 0:
            db.rollback()
            raise BizError(409, "商品状态已变化，请刷新后重试", "INVALID_STATE")
        db.commit()
        db.refresh(product)
        return ok(_detail_payload(db, product, current_user), msg="已下架")

    if product.status != "draft":
        raise BizError(409, "只有草稿可以上架", "INVALID_STATE")

    missing = []
    if not (product.title or "").strip():
        missing.append("标题")
    if product.price is None or product.price <= 0:
        missing.append("价格")
    image_count = (
        db.query(func.count(ProductImage.id))
        .filter(ProductImage.product_id == product.id)
        .scalar()
    )
    if not image_count:
        missing.append("图片")
    if product.campus_id is None:
        missing.append("校区")
    if product.category_id is None:
        missing.append("分类")
    if missing:
        raise BizError(400, f"缺少必填项：{'、'.join(missing)}", "INVALID_PARAM")

    result = db.execute(
        update(Product)
        .where(
            Product.id == product.id,
            Product.seller_id == current_user.id,
            Product.status == "draft",
        )
        .values(status="on_sale", published_at=_now_utc_naive())
    )
    if result.rowcount == 0:
        db.rollback()
        raise BizError(409, "商品状态已变化，请刷新后重试", "INVALID_STATE")

    db.commit()
    db.refresh(product)
    return ok(_detail_payload(db, product, current_user), msg="发布成功")
