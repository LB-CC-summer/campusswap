import re
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

_PRICE_RE = re.compile(r"^\d{1,8}(\.\d{1,2})?$")


def _to_price(value: Any) -> str:
    """价格兼容三种写法：'260.00' / 260 / 260.0，统一成两位小数字符串。"""
    if isinstance(value, bool):
        raise ValueError("价格不合法")
    if isinstance(value, (int, float, Decimal)):
        value = f"{Decimal(str(value)):.2f}"
    if not isinstance(value, str) or not _PRICE_RE.fullmatch(value):
        raise ValueError("价格须为非负数，最多两位小数")
    return value


class ListingDraftIn(BaseModel):
    """POST /api/listing-drafts 请求体（字段名对外小驼峰）。"""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    title: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    price: str
    category_id: int = Field(alias="categoryId")
    campus_id: int = Field(alias="campusId")
    support_mail: bool = Field(default=False, alias="supportMail")
    attributes: dict[str, Any] | None = None
    images: list[str] = Field(default_factory=list, max_length=9)
    status: str = Field(default="draft")

    @field_validator("price", mode="before")
    @classmethod
    def _price(cls, value: Any) -> str:
        return _to_price(value)

    @field_validator("status")
    @classmethod
    def _status(cls, value: str) -> str:
        if value not in ("draft", "on_sale"):
            raise ValueError("status 只能是 draft 或 on_sale")
        return value


class CreateProductIn(BaseModel):
    """POST /api/products：发布页直接建商品（默认直接上架）。

    兼容前端 `createProduct(payload: Partial<ProductDetail>)`：
    price 可能是数字，images 可能是字符串数组或 {url, sortNo} 对象数组。
    """

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    title: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    price: Any
    category_id: int = Field(alias="categoryId")
    campus_id: int = Field(alias="campusId")
    support_mail: bool = Field(default=False, alias="supportMail")
    attributes: dict[str, Any] | None = None
    images: list[Any] = Field(default_factory=list, max_length=9)
    status: str = Field(default="on_sale")

    @field_validator("price", mode="before")
    @classmethod
    def _price(cls, value: Any) -> str:
        return _to_price(value)

    @field_validator("status")
    @classmethod
    def _status(cls, value: str) -> str:
        if value not in ("draft", "on_sale"):
            raise ValueError("status 只能是 draft 或 on_sale")
        return value


class ProductPatchIn(BaseModel):
    """PATCH /api/products/{productId} 请求体。"""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    title: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    price: Any = None
    category_id: int | None = Field(default=None, alias="categoryId")
    campus_id: int | None = Field(default=None, alias="campusId")
    support_mail: bool | None = Field(default=None, alias="supportMail")
    attributes: dict[str, Any] | None = None
    images: list[Any] | None = Field(default=None, max_length=9)
    status: str | None = None

    @field_validator("price", mode="before")
    @classmethod
    def _price(cls, value: Any) -> str | None:
        return None if value is None else _to_price(value)

    @field_validator("status")
    @classmethod
    def _status(cls, value: str | None) -> str | None:
        # 卖家下架：on_sale → removed（《07》P3，终态）。其余迁移由路由层按白名单拒绝。
        if value is not None and value not in ("draft", "on_sale", "removed"):
            raise ValueError("status 只能是 draft、on_sale 或 removed")
        return value
