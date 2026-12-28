"""Model bảng lessons: lưu các bài học thuộc về từng khóa học."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import Base

if TYPE_CHECKING:
    from app.models.course import Course
    from app.models.lesson_progress import LessonProgress


class Lesson(Base):
    """Bảng lưu bài học; video chỉ lưu đường dẫn URL, không lưu file nhị phân trong DB."""

    __tablename__ = "lessons"
    __table_args__ = (
        CheckConstraint("position >= 1", name="ck_lessons_position_positive"),
        # Không cho phép hai bài học trùng thứ tự trong cùng một khóa học.
        UniqueConstraint("course_id", "position", name="uq_lessons_course_position"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    course_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("courses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    video_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    course: Mapped[Course] = relationship(back_populates="lessons")
    progress_records: Mapped[list[LessonProgress]] = relationship(
        back_populates="lesson",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Lesson id={self.id} course_id={self.course_id} position={self.position}>"
