"""Model bảng courses: lưu thông tin khóa học do quản trị viên tạo."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import Base

if TYPE_CHECKING:
    from app.models.enrollment import Enrollment
    from app.models.lesson import Lesson


class CourseStatus:
    """Trạng thái hiển thị của khóa học."""

    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"
    ALL = (DRAFT, PUBLISHED, ARCHIVED)


class CourseTopic:
    """Danh sách chủ đề chuẩn của khóa học dùng chung giữa Backend, Web và Flutter."""

    FRONTEND = "Frontend"
    BACKEND = "Backend"
    MOBILE = "Mobile"
    DATABASE = "Database"
    PROGRAMMING = "Programming"
    UI_UX = "UI/UX"
    ALL = (FRONTEND, BACKEND, MOBILE, DATABASE, PROGRAMMING, UI_UX)


class Course(Base):
    """Bảng lưu danh mục khóa học; ưu tiên chuyển sang ARCHIVED thay vì xóa cứng."""

    __tablename__ = "courses"
    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_courses_price_non_negative"),
        CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED', 'ARCHIVED')",
            name="ck_courses_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    thumbnail: Mapped[str | None] = mapped_column(String(500), nullable=True)
    topic: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
        default=Decimal("0.00"),
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=CourseStatus.DRAFT)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    lessons: Mapped[list[Lesson]] = relationship(
        back_populates="course",
        cascade="all, delete-orphan",
        order_by="Lesson.position",
    )
    enrollments: Mapped[list[Enrollment]] = relationship(
        back_populates="course",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"<Course id={self.id} title={self.title!r} status={self.status!r}>"
