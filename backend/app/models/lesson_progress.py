"""Model bảng lesson_progress: theo dõi tiến độ hoàn thành bài học của người dùng."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import Base

if TYPE_CHECKING:
    from app.models.lesson import Lesson
    from app.models.user import User


class LessonProgress(Base):
    """Bảng lưu trạng thái hoàn thành của từng cặp (người dùng, bài học)."""

    __tablename__ = "lesson_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "lesson_id", name="uq_lesson_progress_user_lesson"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    lesson_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("lessons.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    is_completed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    user: Mapped[User] = relationship(back_populates="lesson_progress_records")
    lesson: Mapped[Lesson] = relationship(back_populates="progress_records")

    def __repr__(self) -> str:
        return (
            f"<LessonProgress id={self.id} user_id={self.user_id} "
            f"lesson_id={self.lesson_id} is_completed={self.is_completed}>"
        )
