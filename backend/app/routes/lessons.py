"""API xem nội dung bài học và đánh dấu hoàn thành bài học cho người học.

Hai endpoint chỉ dành cho tài khoản `USER` đã đăng ký khóa học chứa bài học:
- `GET /api/lessons/<int:lesson_id>`: xem `content` và `video_url` của bài học.
- `POST /api/lessons/<int:lesson_id>/complete`: đánh dấu bài học đã hoàn thành.

Nguyên tắc phân quyền và bảo mật:
- Bắt buộc JWT hợp lệ và role `USER` (thông qua `@roles_required(UserRole.USER)`).
- Tài khoản `ADMIN` không truy cập hai endpoint này trong phạm vi MVP hiện tại.
- Luôn lấy người dùng từ `g.current_user`, tuyệt đối không nhận `user_id` từ client.
- Đối chiếu bảng `enrollments` theo cặp `(current_user.id, lesson.course_id)`.
"""

from __future__ import annotations

from datetime import UTC, datetime

from flask import Blueprint, Response, current_app, g, jsonify
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.models.enrollment import Enrollment
from app.models.lesson import Lesson
from app.models.lesson_progress import LessonProgress
from app.models.user import User, UserRole
from app.utils.auth import roles_required

lessons_bp = Blueprint("lessons", __name__, url_prefix="/api/lessons")

_COMPLETED_MESSAGE = "Bài học đã được đánh dấu hoàn thành."
_ALREADY_COMPLETED_MESSAGE = "Bài học này đã được đánh dấu hoàn thành trước đó."


def _get_session() -> Session:
    """Tạo SQLAlchemy Session từ session factory đã gắn vào Flask app."""
    session_factory: sessionmaker[Session] = current_app.extensions["db_session_factory"]
    return session_factory()


def _serialize_lesson(
    lesson: Lesson,
    progress: LessonProgress | None = None,
) -> dict[str, int | str | bool | None]:
    """Chuyển bản ghi Lesson thành JSON đầy đủ kèm tiến độ cho người học đã đăng ký."""
    is_completed = bool(progress is not None and progress.is_completed)
    completed_at = (
        progress.completed_at.isoformat()
        if is_completed and progress is not None and progress.completed_at is not None
        else None
    )
    return {
        "id": lesson.id,
        "course_id": lesson.course_id,
        "title": lesson.title,
        "content": lesson.content,
        "video_url": lesson.video_url,
        "position": lesson.position,
        "is_completed": is_completed,
        "completed_at": completed_at,
    }


def _find_lesson_for_user(
    session: Session,
    *,
    user_id: int,
    lesson_id: int,
) -> tuple[Lesson | None, tuple[Response, int] | None]:
    """Kiểm tra bài học tồn tại và người dùng đã đăng ký khóa học chứa bài học đó."""
    lesson = session.scalar(select(Lesson).where(Lesson.id == lesson_id))
    if lesson is None:
        return None, (jsonify({"error": "Không tìm thấy bài học."}), 404)

    enrollment_id = session.scalar(
        select(Enrollment.id).where(
            Enrollment.user_id == user_id,
            Enrollment.course_id == lesson.course_id,
        )
    )
    if enrollment_id is None:
        return None, (jsonify({"error": "Bạn chưa đăng ký khóa học chứa bài học này."}), 403)

    return lesson, None


@lessons_bp.get("/<int:lesson_id>")
@roles_required(UserRole.USER)
def get_lesson_content(lesson_id: int) -> tuple[Response, int]:
    """Trả nội dung bài học nếu người dùng `USER` hiện tại đã đăng ký khóa học tương ứng."""
    # Luôn lấy user từ JWT đã xác thực trong database, không dùng user_id do client gửi.
    current_user: User = g.current_user

    session = _get_session()
    try:
        lesson, error = _find_lesson_for_user(
            session,
            user_id=current_user.id,
            lesson_id=lesson_id,
        )
        if error is not None or lesson is None:
            return error or (jsonify({"error": "Không tìm thấy bài học."}), 404)

        progress = session.scalar(
            select(LessonProgress).where(
                LessonProgress.user_id == current_user.id,
                LessonProgress.lesson_id == lesson.id,
            )
        )
        return jsonify({"lesson": _serialize_lesson(lesson, progress)}), 200
    finally:
        session.close()


@lessons_bp.post("/<int:lesson_id>/complete")
@roles_required(UserRole.USER)
def complete_lesson(lesson_id: int) -> tuple[Response, int]:
    """Đánh dấu bài học đã hoàn thành trong bảng `lesson_progress` cho `USER` hiện tại."""
    # Không nhận user_id từ request; luôn lấy người dùng hiện tại từ JWT đã xác thực.
    current_user: User = g.current_user

    session = _get_session()
    try:
        lesson, error = _find_lesson_for_user(
            session,
            user_id=current_user.id,
            lesson_id=lesson_id,
        )
        if error is not None or lesson is None:
            return error or (jsonify({"error": "Không tìm thấy bài học."}), 404)

        progress = session.scalar(
            select(LessonProgress).where(
                LessonProgress.user_id == current_user.id,
                LessonProgress.lesson_id == lesson.id,
            )
        )
        if progress is not None:
            if progress.is_completed:
                # Đã hoàn thành trước đó: không tạo bản ghi trùng và giữ nguyên completed_at cũ.
                return jsonify({"message": _ALREADY_COMPLETED_MESSAGE}), 200
            progress.is_completed = True
            progress.completed_at = datetime.now(UTC)
            session.commit()
            return jsonify({"message": _COMPLETED_MESSAGE}), 200

        session.add(
            LessonProgress(
                user_id=current_user.id,
                lesson_id=lesson.id,
                is_completed=True,
                completed_at=datetime.now(UTC),
            )
        )
        session.commit()
        return jsonify({"message": _COMPLETED_MESSAGE}), 200
    except IntegrityError:
        # Rollback trước rồi truy vấn lại DB bằng lesson_id (tránh lazy-load sau rollback).
        session.rollback()
        existing = session.scalar(
            select(LessonProgress).where(
                LessonProgress.user_id == current_user.id,
                LessonProgress.lesson_id == lesson_id,
            )
        )
        if existing is not None and existing.is_completed:
            return jsonify({"message": _ALREADY_COMPLETED_MESSAGE}), 200
        # Không có bản ghi hoàn thành thì để lỗi đi qua error handler chuẩn (HTTP 500).
        raise
    finally:
        session.close()
