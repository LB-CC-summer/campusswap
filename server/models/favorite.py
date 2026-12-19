import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column

from db.session import Base


class Favorite(Base):
    __tablename__ = "favorite"

    # SQLite 测试库需要 INTEGER 主键才能自增；MySQL 上仍是 BIGINT
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE")
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("product.id", ondelete="CASCADE")
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(),
        default=lambda: datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
    )
