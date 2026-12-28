"""API xem nội dung chi tiết bài học dành cho người học đã đăng ký khóa học.

Endpoint:
- `GET /api/lessons/<int:lesson_id>`: chỉ tài khoản `USER` đã đăng ký khóa học chứa
  bài học đó mới được phép xem `content` và `video_url`.

Nguyên tắc phân quyền và bảo mật:
- Bắt buộc JWT hợp lệ và role `USER` (thông qua `@roles_required(UserRole.USER)`).
- Tài khoản `ADMIN` không truy cập endpoint này trong phạm vi MVP hiện tại.
- Luôn lấy người dùng từ `g.current_user`, tuyệt đối không nhận `user_id` từ client.
- Đối chiếu bảng `enrollments` theo cặp `(current_user.id, lesson.course_id)`.
"""

from __future__ import annotations

from flask import Blueprint, Response, current_app, g, jsonify
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.enrollment import Enrollment
from app.models.lesson import Lesson
from app.models.user import User, UserRole
from app.utils.auth import roles_required

lessons_bp = Blueprint("lessons", __name__, url_prefix="/api/lessons")


def _get_session() -> Session:
    """Tạo SQLAlchemy Session từ session factory đã gắn vào Flask app."""
    session_factory: sessionmaker[Session] = current_app.extensions["db_session_factory"]
    return session_factory()


def _serialize_lesson(lesson: Lesson) -> dict[str, int | str | None]:
    """Chuyển bản ghi Lesson thành JSON đầy đủ cho người học đã đăng ký."""
    return {
        "id": lesson.id,
        "course_id": lesson.course_id,
        "title": lesson.title,
        "content": lesson.content,
        "video_url": lesson.video_url,
        "position": lesson.position,
    }


@lessons_bp.get("/<int:lesson_id>")
@roles_required(UserRole.USER)
def get_lesson_content(lesson_id: int) -> tuple[Response, int]:
    """Trả nội dung bài học nếu người dùng `USER` hiện tại đã đăng ký khóa học tương ứng."""
    # Luôn lấy user từ JWT đã xác thực trong database, không dùng user_id do client gửi.
    current_user: User = g.current_user

    session = _get_session()
    try:
        # Bước 1: kiểm tra bài học có tồn tại trong bảng lessons không.
        lesson = session.scalar(select(Lesson).where(Lesson.id == lesson_id))
        if lesson is None:
            return jsonify({"error": "Không tìm thấy bài học."}), 404

        # Bước 2: kiểm tra user hiện tại đã có bản ghi đăng ký khóa học chứa bài học chưa.
        enrollment_id = session.scalar(
            select(Enrollment.id).where(
                Enrollment.user_id == current_user.id,
                Enrollment.course_id == lesson.course_id,
            )
        )
        if enrollment_id is None:
            return jsonify({"error": "Bạn chưa đăng ký khóa học chứa bài học này."}), 403

        return jsonify({"lesson": _serialize_lesson(lesson)}), 200
    finally:
        session.close()
