"""Model bảng cart_items: lưu giỏ hàng khóa học của từng tài khoản USER."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import Base

if TYPE_CHECKING:
    from app.models.course import Course
    from app.models.user import User


class CartItem(Base):
    """Bảng lưu các khóa học đang nằm trong giỏ hàng của người dùng."""

    __tablename__ = "cart_items"
    __table_args__ = (
        # Không cho phép thêm trùng cùng một khóa học vào giỏ của cùng một người dùng.
        UniqueConstraint("user_id", "course_id", name="uq_cart_items_user_course"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    course_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("courses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    user: Mapped[User] = relationship()
    course: Mapped[Course] = relationship()

    def __repr__(self) -> str:
        return f"<CartItem id={self.id} user_id={self.user_id} course_id={self.course_id}>"
