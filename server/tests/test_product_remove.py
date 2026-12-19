"""卖家下架（on_sale → removed）的接口测试。

被测对象：`modules.products.schemas.ProductPatchIn` 的 status 校验、
`modules.products.router.update_product` 的 removed 分支，以及下架后
列表 / 详情 / 我的发布三处的口径。

契约依据：
- 《07-状态机与并发规则说明》P3：`on_sale → removed`，操作者为卖家；
  卖家在 `reserved` 时不得直接下架（须先取消交易）；`removed` 是终态，
  不可回到任何状态（I1）。
- 《02》product 表用途：removed 不删除历史交易与交付记录。
- 《04》T06：已售出或已下架的商品允许查看历史信息，必须返回真实 status。

测试不连 MySQL：用 SQLite 内存库 + FastAPI TestClient，走真实路由、
真实鉴权依赖与真实 SQLAlchemy 语句（含带前置状态的原子 UPDATE）。
"""

from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from core.errors import register_exception_handlers
from core.response import BizError
from core.security import create_token
from db.session import Base, get_db
from models.campus import Campus
from models.category import Category
from models.favorite import Favorite
from models.product import Product, ProductImage
from models.user import User, UserProfile
import core.ratelimit as _ratelimit

# 导入 products.router 时模块顶层会注册 `pricing:suggest`（60 次/60 秒）。
# 这在生产是对的，但会污染同进程跑全量 pytest 时的限频器注册表：
# tests/test_ratelimit.py 随后用同名 2 次/60 秒注册就会被 get_limiter 拒绝。
# 与 test_ratelimit.py 的 autouse reset_all_limiters 不冲突——它只清计数，
# 不清注册表。所以这里承担「导入副作用由本文件负责还原」。
_limiter_names_before_import = set(_ratelimit._LIMITERS)

from modules.products.router import router, update_product  # noqa: E402
from modules.products.schemas import ProductPatchIn  # noqa: E402

for _name in set(_ratelimit._LIMITERS) - _limiter_names_before_import:
    _ratelimit._LIMITERS.pop(_name, None)

SELLER_ID = 1
OTHER_ID = 2


# ---------------------------------------------------------------- 入参校验

@pytest.mark.parametrize("status", ["draft", "on_sale", "removed"])
def test_patch_schema_accepts_known_status(status):
    assert ProductPatchIn(status=status).status == status


@pytest.mark.parametrize("status", ["reserved", "sold", "off_shelf", "Removed", ""])
def test_patch_schema_rejects_other_status(status):
    # reserved / sold 由系统或交易流程迁移，卖家不能通过 PATCH 直接写
    with pytest.raises(ValidationError):
        ProductPatchIn(status=status)


def test_patch_schema_removed_only_marks_status_field():
    body = ProductPatchIn(status="removed")
    assert body.model_dump(exclude_unset=True) == {"status": "removed"}


# ---------------------------------------------------------------- 测试夹具

class Env:
    """一套隔离的内存库 + 已挂好路由的 app。"""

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
        self.db = self.Session()

        self.db.add_all(
            [
                Campus(id=1, name="大学城校区", short_name="大学城", city="广州"),
                Category(id=1, name="教材", parent_id=None),
                User(id=SELLER_ID, email="seller@test.local", password_hash="x",
                     nickname="卖家", role="user", status="active"),
                User(id=OTHER_ID, email="other@test.local", password_hash="x",
                     nickname="路人", role="user", status="active"),
                UserProfile(user_id=SELLER_ID, campus_id=1, verified_status="verified",
                            allow_contact=True),
            ]
        )
        self.db.commit()

        self.seller_token = create_token(SELLER_ID, "user")
        self.other_token = create_token(OTHER_ID, "user")

        self.app = FastAPI()
        register_exception_handlers(self.app)
        self.app.include_router(router)

        db = self.db

        def override_get_db():
            # 与生产一致：请求异常时回滚，不把半截改动留在会话里
            try:
                yield db
            except Exception:
                db.rollback()
                raise

        self.app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(self.app)

    def auth(self, token):
        return {"Authorization": f"Bearer {token}"}

    def add_product(self, pid=10, status="on_sale", seller_id=SELLER_ID, **extra):
        values = dict(
            id=pid,
            seller_id=seller_id,
            category_id=1,
            campus_id=1,
            title="软件工程二手课本",
            description="九成新，含少量笔记",
            price=Decimal("5.00"),
            support_mail=False,
            status=status,
            attributes={"condition": "九成新"},
            view_count=3,
            published_at=None if status == "draft" else _DT,
        )
        values.update(extra)
        product = Product(**values)
        self.db.add(product)
        self.db.add(ProductImage(id=pid * 100, product_id=pid, url="/uploads/cover.png", sort_no=0))
        self.db.commit()
        return product

    def status_in_db(self, pid):
        self.db.expire_all()
        return self.db.execute(
            text("SELECT status FROM product WHERE id = :id"), {"id": pid}
        ).scalar()

    def close(self):
        self.db.close()
        self.engine.dispose()


_DT = Product.__table__.c.created_at.default.arg(None) or None


@pytest.fixture()
def env():
    # 固定时间：避免 published_at 为空时 _iso(None) 也正常，但断言需要非空值
    import datetime as _dt

    global _DT
    _DT = _dt.datetime(2026, 12, 1, 10, 0, 0)
    e = Env()
    try:
        yield e
    finally:
        e.close()


# ---------------------------------------------------------------- 成功路径

def test_seller_delists_on_sale_product(env):
    env.add_product(status="on_sale")
    r = env.client.patch(
        "/api/products/10", json={"status": "removed"}, headers=env.auth(env.seller_token)
    )
    assert r.status_code == 200
    body = r.json()
    assert body["msg"] == "已下架"
    data = body["data"]
    assert data["status"] == "removed"
    assert data["buyDisabled"] is True
    assert data["canContact"] is False
    assert data["isOwner"] is True
    assert env.status_in_db(10) == "removed"


def test_delist_keeps_other_fields_and_published_at(env):
    env.add_product(status="on_sale")
    before = env.db.get(Product, 10)
    published_before = before.published_at
    r = env.client.patch(
        "/api/products/10", json={"status": "removed"}, headers=env.auth(env.seller_token)
    )
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["title"] == "软件工程二手课本"
    assert data["price"] == "5.00"
    assert data["description"] == "九成新，含少量笔记"
    assert data["attributes"] == {"condition": "九成新"}
    assert data["viewCount"] == 3
    # 下架只是改状态：发布时间、图片、收藏都不动
    assert data["publishedAt"] is not None
    assert [img["url"] for img in data["images"]] == ["/uploads/cover.png"]
    assert before.published_at == published_before
    assert env.db.get(ProductImage, 1000).url == "/uploads/cover.png"


def test_delist_keeps_favorite_history(env):
    # 《07》P3：下架不删除历史记录——收藏行仍在
    env.add_product(status="on_sale")
    env.db.add(Favorite(id=1, user_id=OTHER_ID, product_id=10))
    env.db.commit()
    r = env.client.patch(
        "/api/products/10", json={"status": "removed"}, headers=env.auth(env.seller_token)
    )
    assert r.status_code == 200
    env.db.expire_all()
    assert env.db.get(Favorite, 1) is not None


# ---------------------------------------------------------------- 身份与存在性

def test_anonymous_cannot_delist(env):
    env.add_product(status="on_sale")
    r = env.client.patch("/api/products/10", json={"status": "removed"})
    assert r.status_code == 401
    assert r.json()["bizCode"] == "UNAUTHORIZED"
    assert env.status_in_db(10) == "on_sale"


def test_non_owner_cannot_delist(env):
    env.add_product(status="on_sale")
    r = env.client.patch(
        "/api/products/10", json={"status": "removed"}, headers=env.auth(env.other_token)
    )
    assert r.status_code == 403
    assert r.json()["bizCode"] == "NO_PERMISSION"
    assert env.status_in_db(10) == "on_sale"


def test_delist_missing_product_returns_404(env):
    r = env.client.patch(
        "/api/products/999", json={"status": "removed"}, headers=env.auth(env.seller_token)
    )
    assert r.status_code == 404
    assert r.json()["bizCode"] == "PRODUCT_NOT_FOUND"


def test_removed_is_not_in_check_order_when_owner_mismatch(env):
    # 非本人 + 已下架：归属校验先于状态校验 → 仍是 403，不泄露状态细节
    env.add_product(status="removed")
    r = env.client.patch(
        "/api/products/10", json={"status": "removed"}, headers=env.auth(env.other_token)
    )
    assert r.status_code == 403
    assert r.json()["bizCode"] == "NO_PERMISSION"


# ---------------------------------------------------------------- 状态机白名单

@pytest.mark.parametrize("source", ["draft", "reserved", "sold", "removed"])
def test_non_on_sale_states_cannot_be_delisted(env, source):
    # reserved 须先取消交易；removed / sold 为终态；draft 走草稿链路
    env.add_product(status=source)
    r = env.client.patch(
        "/api/products/10", json={"status": "removed"}, headers=env.auth(env.seller_token)
    )
    assert r.status_code == 409
    assert r.json()["bizCode"] == "INVALID_STATE"
    assert env.status_in_db(10) == source


def test_removed_is_terminal_cannot_relist(env):
    env.add_product(status="removed")
    r = env.client.patch(
        "/api/products/10", json={"status": "on_sale"}, headers=env.auth(env.seller_token)
    )
    assert r.status_code == 409
    assert r.json()["bizCode"] == "INVALID_STATE"
    assert env.status_in_db(10) == "removed"


def test_removed_cannot_be_reported_as_changed_to_sold_or_reserved(env):
    env.add_product(status="on_sale")
    for bad in ("reserved", "sold", "off_shelf"):
        r = env.client.patch(
            "/api/products/10", json={"status": bad}, headers=env.auth(env.seller_token)
        )
        assert r.status_code == 400
        assert r.json()["bizCode"] == "INVALID_PARAM"
    assert env.status_in_db(10) == "on_sale"


def test_repeated_delist_second_call_is_409(env):
    env.add_product(status="on_sale")
    first = env.client.patch(
        "/api/products/10", json={"status": "removed"}, headers=env.auth(env.seller_token)
    )
    assert first.status_code == 200
    second = env.client.patch(
        "/api/products/10", json={"status": "removed"}, headers=env.auth(env.seller_token)
    )
    assert second.status_code == 409
    assert second.json()["bizCode"] == "INVALID_STATE"
    assert env.status_in_db(10) == "removed"


# ---------------------------------------------------------------- 与字段编辑混用

def test_delist_with_field_edit_on_on_sale_is_rejected_without_side_effect(env):
    # 在售商品不允许编辑字段（既有口径）；夹带 status=removed 也不能绕过
    env.add_product(status="on_sale")
    r = env.client.patch(
        "/api/products/10",
        json={"status": "removed", "title": "改个标题"},
        headers=env.auth(env.seller_token),
    )
    assert r.status_code == 409
    assert r.json()["bizCode"] == "INVALID_STATE"
    env.db.expire_all()
    row = env.db.get(Product, 10)
    assert row.status == "on_sale"
    assert row.title == "软件工程二手课本"


def test_delist_with_images_payload_on_on_sale_is_rejected(env):
    env.add_product(status="on_sale")
    r = env.client.patch(
        "/api/products/10",
        json={"status": "removed", "images": []},
        headers=env.auth(env.seller_token),
    )
    assert r.status_code == 409
    assert env.status_in_db(10) == "on_sale"
    env.db.expire_all()
    assert env.db.get(ProductImage, 1000) is not None


def test_delist_draft_with_field_edit_stays_draft(env):
    # 草稿夹带 removed：字段可先改，但 removed 只认 on_sale → 409，整单不落库
    env.add_product(status="draft", title="草稿标题")
    r = env.client.patch(
        "/api/products/10",
        json={"status": "removed", "title": "被改的标题"},
        headers=env.auth(env.seller_token),
    )
    assert r.status_code == 409
    assert r.json()["bizCode"] == "INVALID_STATE"
    env.db.expire_all()
    row = env.db.get(Product, 10)
    assert row.status == "draft"
    assert row.title == "草稿标题"


# ---------------------------------------------------------------- 并发保护

def test_concurrent_lock_wins_over_stale_delist(env):
    # 路由读到的是会话里的 on_sale，但另一事务已把商品置为 reserved：
    # 带前置状态的原子 UPDATE 影响 0 行 → 409，不能把已锁定的商品下架
    env.add_product(status="on_sale")
    db = env.db
    product = db.get(Product, 10)
    db.execute(text("UPDATE product SET status = 'reserved' WHERE id = 10"))
    db.commit()
    assert product.status == "on_sale"  # 会话内是过期对象（expire_on_commit=False）

    with pytest.raises(BizError) as caught:
        update_product(
            10,
            ProductPatchIn(status="removed"),
            db=db,
            current_user=db.get(User, SELLER_ID),
        )
    assert caught.value.status == 409
    assert caught.value.biz_code == "INVALID_STATE"
    assert env.status_in_db(10) == "reserved"


# ---------------------------------------------------------------- 下架后的可见性

def test_removed_product_leaves_market_list(env):
    env.add_product(pid=10, status="on_sale")
    env.add_product(pid=11, status="on_sale", title="仍在售的台灯")
    env.db.add(
        Product(id=12, seller_id=SELLER_ID, category_id=1, campus_id=1,
                title="已下架旧货", description="x", price=Decimal("9.00"),
                support_mail=False, status="removed", attributes={"condition": "八成新"},
                view_count=0, published_at=_DT)
    )
    env.db.commit()
    r = env.client.patch(
        "/api/products/10", json={"status": "removed"}, headers=env.auth(env.seller_token)
    )
    assert r.status_code == 200

    for path in ("/api/products", "/api/product/list"):
        listed = env.client.get(path).json()["data"]
        ids = [item["id"] for item in listed["items"]]
        assert 11 in ids
        assert 10 not in ids
        assert 12 not in ids


def test_removed_product_detail_still_shows_real_status(env):
    # 历史信息可看（《04》T06），status 如实为 removed，且不可购买、不可咨询
    env.add_product(status="on_sale")
    env.client.patch(
        "/api/products/10", json={"status": "removed"}, headers=env.auth(env.seller_token)
    )
    for path in ("/api/product/10", "/api/products/10"):
        r = env.client.get(path, headers=env.auth(env.other_token))
        assert r.status_code == 200
        data = r.json()["data"]
        assert data["status"] == "removed"
        assert data["buyDisabled"] is True
        assert data["canContact"] is False
        assert data["isOwner"] is False
    # 匿名也能看历史详情（非草稿）
    anon = env.client.get("/api/product/10")
    assert anon.status_code == 200
    assert anon.json()["data"]["status"] == "removed"


def test_removed_product_not_in_mine_and_status_removed_rejected(env):
    # S-1 口径：我的发布只含 draft / on_sale；removed 不在其中，且 ?status=removed 返回 400
    env.add_product(status="on_sale")
    env.client.patch(
        "/api/products/10", json={"status": "removed"}, headers=env.auth(env.seller_token)
    )
    r = env.client.get("/api/products/mine", headers=env.auth(env.seller_token))
    assert r.status_code == 200
    assert 10 not in [item["id"] for item in r.json()["data"]["items"]]

    r2 = env.client.get(
        "/api/products/mine?status=removed", headers=env.auth(env.seller_token)
    )
    assert r2.status_code == 400
    assert r2.json()["bizCode"] == "INVALID_PARAM"
