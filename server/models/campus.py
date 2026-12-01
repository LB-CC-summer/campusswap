from sqlalchemy import BigInteger, Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from db.session import Base


class Campus(Base):
    __tablename__ = "campus"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(32), unique=True)
    short_name: Mapped[str] = mapped_column(String(20), unique=True)
    city: Mapped[str] = mapped_column(String(32))
    is_cross_city: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_no: Mapped[int] = mapped_column(Integer, default=0)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
