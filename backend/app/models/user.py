"""Model bảng users: lưu thông tin tài khoản người học và quản trị viên."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import Base

if TYPE_CHECKING:
    from app.models.enrollment import Enrollment
    from app.models.lesson_progress import LessonProgress


class UserRole:
    """Các vai trò hợp lệ trong hệ thống MVP."""

    USER = "USER"
    ADMIN = "ADMIN"
    ALL = (USER, ADMIN)


class User(Base):
    """Bảng lưu thông tin người dùng; không bao giờ lưu mật khẩu dạng văn bản thuần."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('USER', 'ADMIN')", name="ck_users_role"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Tên đăng nhập duy nhất do người dùng chọn khi đăng ký.
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    # Giữ cột full_name để tương thích lược đồ ban đầu (mặc định bằng username nếu chưa nhập riêng).
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    # Email phải duy nhất trong toàn hệ thống.
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default=UserRole.USER)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    enrollments: Mapped[list[Enrollment]] = relationship(
        back_populates="user",
        passive_deletes=True,
    )
    lesson_progress_records: Mapped[list[LessonProgress]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return (
            f"<User id={self.id} username={self.username!r} "
            f"email={self.email!r} role={self.role!r}>"
        )
