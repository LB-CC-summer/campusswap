import datetime

from sqlalchemy import BigInteger, DateTime, Enum, ForeignKey, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.session import Base


class User(Base):
    __tablename__ = "user"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(100))
    nickname: Mapped[str] = mapped_column(String(32))
    avatar_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(
        Enum("user", "admin", "super_admin", name="user_role"), default="user"
    )
    status: Mapped[str] = mapped_column(
        Enum("active", "disabled", name="user_status"), default="active"
    )
    disabled_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(), default=datetime.datetime.now
    )
    last_login_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(), nullable=True
    )

    profile: Mapped["UserProfile"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class UserProfile(Base):
    __tablename__ = "user_profile"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    campus_id: Mapped[int] = mapped_column(
        ForeignKey("campus.id", ondelete="RESTRICT")
    )
    verified_status: Mapped[str] = mapped_column(
        Enum("none", "verified", name="verified_status"), default="none"
    )
    phone_enc: Mapped[bytes | None] = mapped_column(LargeBinary(255), nullable=True)
    allow_contact: Mapped[bool] = mapped_column(default=True)
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(), default=datetime.datetime.now
    )

    user: Mapped[User] = relationship(back_populates="profile")
