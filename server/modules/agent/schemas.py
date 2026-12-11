from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

SORT_VALUES = {"latest", "price_asc", "price_desc", "popular"}


class AgentSearchBody(BaseModel):
    """POST /api/ai/search 请求体，与前端 `searchByAgent` 对齐。"""

    query: str = Field(..., min_length=1, max_length=200)
    sessionId: str | None = Field(default=None, max_length=64)
    page: int = Field(default=1, ge=1)
    pageSize: int = Field(default=20, ge=1, le=50)
    sort: str = Field(default="latest")

    @field_validator("query")
    @classmethod
    def _strip_query(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("query 不能为空")
        return value

    @field_validator("sort")
    @classmethod
    def _check_sort(cls, value: str) -> str:
        if value not in SORT_VALUES:
            raise ValueError("sort 参数不合法")
        return value


class AgentCopyBody(BaseModel):
    """POST /api/ai/copy 请求体，字段以《api-pricing-copy》3.1 为准。"""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    text: str = Field(..., min_length=1, max_length=200)
    category_id: int = Field(..., alias="categoryId")
    campus_id: int | None = Field(default=None, alias="campusId")
    attributes: dict[str, Any] | None = None

    @field_validator("text", mode="before")
    @classmethod
    def _strip_text(cls, value):
        if not isinstance(value, str):
            return value
        value = value.strip()
        if not value:
            raise ValueError("text 不能为空")
        return value
