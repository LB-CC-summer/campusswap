"""S-1 / S-2 口径：我的发布只含 draft / on_sale，收藏列表只含 on_sale / reserved。

范围依据 docs/beta/scope-decisions.md §五：
- W-1 我的发布：默认只返回当前用户的 draft / on_sale；status 传 reserved/sold/removed 返回 400 INVALID_PARAM
- W-2 收藏列表：join product 后只返回 on_sale / reserved；total 按过滤后算；favorite 行不删除
不连 MySQL：SQLite 内存库 + FastAPI TestClient，走真实路由与鉴权依赖。
"""

from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from core.errors import register_exception_handlers
from core.security import create_token
from db.session import Base, get_db
from models.campus import Campus
from models.category import Category
from models.favorite import Favorite
from models.product import Product, ProductImage
from models.user import User, UserProfile
import core.ratelimit as _ratelimit

# 导入 products.router 时顶层会注册 pricing 限频器；还原注册表，避免污染
# 同进程的 tests/test_ratelimit.py（与 test_product_remove.py 相同处理）。
_limiter_names_before_import = set(_ratelimit._LIMITERS)

from modules.favorites.router import router as favorites_router  # noqa: E402
from modules.products.router import router as products_router  # noqa: E402

for _name in set(_ratelimit._LIMITERS) - _limiter_names_before_import:
    _ratelimit._LIMITERS.pop(_name, None)

SELLER_ID = 1
BUYER_ID = 2
NOW = datetime(2026, 12, 19, 12, 0, 0)

PROD_ON_SALE = 101
PROD_DRAFT = 102
PROD_RESERVED = 103
PROD_SOLD = 104
PROD_REMOVED = 105
PROD_OTHER_SELLER = 107


class Env:
    def __init__(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(
            bind=self.engine, autoflush=False, autocommit=False, expire_on_commit=False
        )
        db = self.Session()
        db.add_all(
            [
                Campus(id=1, name="大学城校区", short_name="大学城", city="广州",
                       is_cross_city=False, sort_no=1, is_enabled=True),
                Category(id=1, name="教材", parent_id=None, sort_no=1),
                User(id=SELLER_ID, email="seller@test.local", password_hash="x",
                     nickname="卖家", role="user", status="active"),
                User(id=BUYER_ID, email="buyer@test.local", password_hash="x",
                     nickname="买家", role="user", status="active"),
                UserProfile(user_id=SELLER_ID, campus_id=1, verified_status="verified",
                            allow_contact=True),
                UserProfile(user_id=BUYER_ID, campus_id=1, verified_status="none",
                            allow_contact=True),
                Product(id=PROD_ON_SALE, seller_id=SELLER_ID, category_id=1, campus_id=1,
                        title="在售教材", price=100, status="on_sale", support_mail=False,
                        view_count=0, published_at=NOW, created_at=NOW, updated_at=NOW),
                Product(id=PROD_DRAFT, seller_id=SELLER_ID, category_id=1, campus_id=1,
                        title="草稿教材", price=90, status="draft", support_mail=False,
                        view_count=0, published_at=None, created_at=NOW, updated_at=NOW),
                Product(id=PROD_RESERVED, seller_id=SELLER_ID, category_id=1, campus_id=1,
                        title="预订教材", price=80, status="reserved", support_mail=False,
                        view_count=0, published_at=NOW, created_at=NOW, updated_at=NOW),
                Product(id=PROD_SOLD, seller_id=SELLER_ID, category_id=1, campus_id=1,
                        title="已售教材", price=70, status="sold", support_mail=False,
                        view_count=0, published_at=NOW, created_at=NOW, updated_at=NOW),
                Product(id=PROD_REMOVED, seller_id=SELLER_ID, category_id=1, campus_id=1,
                        title="下架教材", price=60, status="removed", support_mail=False,
                        view_count=0, published_at=NOW, created_at=NOW, updated_at=NOW),
                Product(id=PROD_OTHER_SELLER, seller_id=BUYER_ID, category_id=1, campus_id=1,
                        title="买家自己的教材", price=50, status="on_sale", support_mail=False,
                        view_count=0, published_at=NOW, created_at=NOW, updated_at=NOW),
            ]
        )
        db.commit()
        db.close()

        self.app = FastAPI()
        register_exception_handlers(self.app)
        self.app.include_router(products_router)
        self.app.include_router(favorites_router)

        def override_get_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()

        self.app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(self.app)
        self.seller_headers = {"Authorization": f"Bearer {create_token(SELLER_ID, 'user')}"}
        self.buyer_headers = {"Authorization": f"Bearer {create_token(BUYER_ID, 'user')}"}

    def set_status(self, product_id: int, status: str) -> None:
        db = self.Session()
        try:
            db.query(Product).filter(Product.id == product_id).update({"status": status})
            db.commit()
        finally:
            db.close()

    def favorite_row_exists(self, user_id: int, product_id: int) -> bool:
        db = self.Session()
        try:
            return (
                db.query(Favorite.id)
                .filter(Favorite.user_id == user_id, Favorite.product_id == product_id)
                .first()
                is not None
            )
        finally:
            db.close()


@pytest.fixture
def env():
    return Env()


# ---------------------------------------------------------------- S-1 我的发布

def test_mine_default_returns_only_draft_and_on_sale(env):
    r = env.client.get("/api/products/mine", headers=env.seller_headers)
    assert r.status_code == 200
    data = r.json()["data"]
    ids = {item["id"] for item in data["items"]}
    assert ids == {PROD_ON_SALE, PROD_DRAFT}
    assert data["total"] == 2


def test_mine_status_draft_returns_only_draft(env):
    r = env.client.get("/api/products/mine?status=draft", headers=env.seller_headers)
    assert r.status_code == 200
    data = r.json()["data"]
    assert [item["id"] for item in data["items"]] == [PROD_DRAFT]
    assert data["total"] == 1


def test_mine_rejects_reserved_sold_removed_status(env):
    for status in ("reserved", "sold", "removed"):
        r = env.client.get(f"/api/products/mine?status={status}", headers=env.seller_headers)
        assert r.status_code == 400, status
        assert r.json()["bizCode"] == "INVALID_PARAM"


def test_mine_requires_login(env):
    r = env.client.get("/api/products/mine")
    assert r.status_code == 401


def test_mine_returns_only_current_users_products(env):
    r = env.client.get("/api/products/mine", headers=env.buyer_headers)
    assert r.status_code == 200
    ids = {item["id"] for item in r.json()["data"]["items"]}
    assert ids == {PROD_OTHER_SELLER}


def test_patch_remove_removes_from_mine(env):
    r = env.client.patch(
        f"/api/products/{PROD_ON_SALE}",
        json={"status": "removed"},
        headers=env.seller_headers,
    )
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "removed"

    r2 = env.client.get("/api/products/mine", headers=env.seller_headers)
    ids = {item["id"] for item in r2.json()["data"]["items"]}
    assert PROD_ON_SALE not in ids
    assert ids == {PROD_DRAFT}
    assert r2.json()["data"]["total"] == 1


# ---------------------------------------------------------------- S-2 收藏

def test_favorite_on_sale_visible_in_list(env):
    r = env.client.post(
        "/api/favorites", json={"productId": PROD_ON_SALE}, headers=env.buyer_headers
    )
    assert r.status_code == 200

    r2 = env.client.get("/api/favorites", headers=env.buyer_headers)
    assert r2.status_code == 200
    data = r2.json()["data"]
    assert [item["id"] for item in data["items"]] == [PROD_ON_SALE]
    assert data["total"] == 1
    assert data["items"][0]["isFavorited"] is True


def test_favorite_reserved_still_visible(env):
    r = env.client.post(
        "/api/favorites", json={"productId": PROD_RESERVED}, headers=env.buyer_headers
    )
    assert r.status_code == 200
    r2 = env.client.get("/api/favorites", headers=env.buyer_headers)
    assert [item["id"] for item in r2.json()["data"]["items"]] == [PROD_RESERVED]
    assert r2.json()["data"]["total"] == 1


def test_favorite_sold_product_hidden_but_row_kept(env):
    env.client.post(
        "/api/favorites", json={"productId": PROD_ON_SALE}, headers=env.buyer_headers
    )
    env.set_status(PROD_ON_SALE, "sold")

    r = env.client.get("/api/favorites", headers=env.buyer_headers)
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["total"] == 0
    assert data["items"] == []
    assert env.favorite_row_exists(BUYER_ID, PROD_ON_SALE) is True


def test_favorite_removed_product_hidden_but_row_kept(env):
    env.client.post(
        "/api/favorites", json={"productId": PROD_ON_SALE}, headers=env.buyer_headers
    )
    env.set_status(PROD_ON_SALE, "removed")

    r = env.client.get("/api/favorites", headers=env.buyer_headers)
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["total"] == 0
    assert data["items"] == []
    assert env.favorite_row_exists(BUYER_ID, PROD_ON_SALE) is True


def test_favorite_draft_not_returned(env):
    db = env.Session()
    try:
        db.add(Favorite(user_id=SELLER_ID, product_id=PROD_DRAFT, created_at=NOW))
        db.commit()
    finally:
        db.close()

    r = env.client.get("/api/favorites", headers=env.seller_headers)
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["total"] == 0
    assert data["items"] == []
    assert env.favorite_row_exists(SELLER_ID, PROD_DRAFT) is True


def test_favorite_other_users_draft_cannot_be_added(env):
    r = env.client.post(
        "/api/favorites", json={"productId": PROD_DRAFT}, headers=env.buyer_headers
    )
    assert r.status_code == 404
    assert r.json()["bizCode"] == "PRODUCT_NOT_FOUND"


def test_favorites_list_requires_login(env):
    r = env.client.get("/api/favorites")
    assert r.status_code == 401
