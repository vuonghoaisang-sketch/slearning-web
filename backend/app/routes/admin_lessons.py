"""API quản trị bài học dành riêng cho tài khoản ADMIN.

Các endpoint:
- `GET /api/admin/courses/<int:course_id>/lessons`: danh sách bài học đầy đủ của một khóa học.
- `POST /api/admin/courses/<int:course_id>/lessons`: thêm bài học mới vào cuối khóa học.
- `PUT /api/admin/lessons/<int:lesson_id>`: cập nhật tiêu đề, nội dung, video_url hoặc vị trí.
- `DELETE /api/admin/lessons/<int:lesson_id>`: xóa bài học và chuẩn hóa lại thứ tự `position`.
"""

from __future__ import annotations

from flask import Blueprint, Response, current_app, jsonify, request
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models.course import Course
from app.models.lesson import Lesson
from app.utils.auth import admin_required

admin_lessons_bp = Blueprint("admin_lessons", __name__, url_prefix="/api/admin")

_TITLE_MAX_LENGTH = 200
_VIDEO_URL_MAX_LENGTH = 500


def _get_session() -> Session:
    """Tạo SQLAlchemy Session từ session factory đã gắn vào Flask app."""
    session_factory: sessionmaker[Session] = current_app.extensions["db_session_factory"]
    return session_factory()


def _serialize_admin_lesson(lesson: Lesson) -> dict[str, int | str | None]:
    """Chuyển bản ghi Lesson thành JSON đầy đủ cho giao diện quản trị Admin."""
    return {
        "id": lesson.id,
        "course_id": lesson.course_id,
        "title": lesson.title,
        "content": lesson.content,
        "video_url": lesson.video_url,
        "position": lesson.position,
    }


def _parse_title(raw_title: object) -> tuple[str | None, str | None]:
    if not isinstance(raw_title, str):
        return None, "Vui lòng nhập tiêu đề bài học (title) hợp lệ."
    cleaned = raw_title.strip()
    if not cleaned:
        return None, "Tiêu đề bài học (title) không được để trống."
    if len(cleaned) > _TITLE_MAX_LENGTH:
        return None, f"Tiêu đề bài học không được vượt quá {_TITLE_MAX_LENGTH} ký tự."
    return cleaned, None


def _parse_video_url(raw_url: object) -> tuple[str | None, str | None]:
    if raw_url is None:
        return None, None
    if not isinstance(raw_url, str):
        return None, "Đường dẫn video (video_url) phải là chuỗi hoặc null."
    cleaned = raw_url.strip()
    if not cleaned:
        return None, None
    if len(cleaned) > _VIDEO_URL_MAX_LENGTH:
        return None, f"Đường dẫn video không được vượt quá {_VIDEO_URL_MAX_LENGTH} ký tự."
    if not (cleaned.startswith("http://") or cleaned.startswith("https://")):
        return None, "Đường dẫn video phải bắt đầu bằng http:// hoặc https://."
    return cleaned, None


@admin_lessons_bp.get("/courses/<int:course_id>/lessons")
@admin_required
def list_admin_course_lessons(course_id: int) -> tuple[Response, int]:
    """Trả về toàn bộ bài học của một khóa học theo đúng thứ tự `position`."""
    session = _get_session()
    try:
        course = session.scalar(select(Course).where(Course.id == course_id))
        if course is None:
            return jsonify({"error": "Không tìm thấy khóa học."}), 404

        lessons = session.scalars(
            select(Lesson)
            .where(Lesson.course_id == course_id)
            .order_by(Lesson.position.asc(), Lesson.id.asc())
        ).all()

        return (
            jsonify({"lessons": [_serialize_admin_lesson(lesson) for lesson in lessons]}),
            200,
        )
    finally:
        session.close()


@admin_lessons_bp.post("/courses/<int:course_id>/lessons")
@admin_required
def create_admin_lesson(course_id: int) -> tuple[Response, int]:
    """Thêm một bài học mới vào khóa học (mặc định nối tiếp `max(position) + 1`)."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Dữ liệu gửi lên phải là JSON hợp lệ."}), 400

    title, title_error = _parse_title(data.get("title"))
    if title_error is not None or title is None:
        return jsonify({"error": title_error}), 400

    raw_content = data.get("content")
    if raw_content is None:
        content = ""
    elif isinstance(raw_content, str):
        content = raw_content.strip()
    else:
        return jsonify({"error": "Nội dung bài học (content) phải là chuỗi."}), 400

    video_url, video_error = _parse_video_url(data.get("video_url"))
    if video_error is not None:
        return jsonify({"error": video_error}), 400

    session = _get_session()
    try:
        course = session.scalar(select(Course).where(Course.id == course_id))
        if course is None:
            return jsonify({"error": "Không tìm thấy khóa học."}), 404

        max_pos = session.scalar(
            select(func.max(Lesson.position)).where(Lesson.course_id == course_id)
        )
        next_pos = int(max_pos or 0) + 1

        raw_position = data.get("position")
        if raw_position is not None:
            if isinstance(raw_position, bool) or not isinstance(raw_position, int) or raw_position < 1:
                return jsonify({"error": "Thứ tự bài học (position) phải là số nguyên >= 1."}), 400
            conflict = session.scalar(
                select(Lesson.id).where(
                    Lesson.course_id == course_id,
                    Lesson.position == raw_position,
                )
            )
            if conflict is not None:
                return jsonify({"error": "Thứ tự bài học (position) đã tồn tại trong khóa này."}), 409
            position = raw_position
        else:
            position = next_pos

        lesson = Lesson(
            course_id=course_id,
            title=title,
            content=content,
            video_url=video_url,
            position=position,
        )
        session.add(lesson)
        session.commit()
        session.refresh(lesson)

        return (
            jsonify(
                {
                    "message": "Thêm bài học thành công.",
                    "lesson": _serialize_admin_lesson(lesson),
                }
            ),
            201,
        )
    finally:
        session.close()


@admin_lessons_bp.put("/lessons/<int:lesson_id>")
@admin_required
def update_admin_lesson(lesson_id: int) -> tuple[Response, int]:
    """Cập nhật từng phần bài học; hỗ trợ đổi vị trí (hoán đổi an toàn với ràng buộc UNIQUE)."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Dữ liệu gửi lên phải là JSON hợp lệ."}), 400

    session = _get_session()
    try:
        lesson = session.scalar(select(Lesson).where(Lesson.id == lesson_id))
        if lesson is None:
            return jsonify({"error": "Không tìm thấy bài học."}), 404

        if "title" in data:
            title, title_error = _parse_title(data["title"])
            if title_error is not None or title is None:
                return jsonify({"error": title_error}), 400
            lesson.title = title

        if "content" in data:
            raw_content = data["content"]
            if not isinstance(raw_content, str):
                return jsonify({"error": "Nội dung bài học (content) phải là chuỗi."}), 400
            lesson.content = raw_content.strip()

        if "video_url" in data:
            video_url, video_error = _parse_video_url(data["video_url"])
            if video_error is not None:
                return jsonify({"error": video_error}), 400
            lesson.video_url = video_url

        if "position" in data:
            raw_pos = data["position"]
            if isinstance(raw_pos, bool) or not isinstance(raw_pos, int) or raw_pos < 1:
                return jsonify({"error": "Thứ tự bài học (position) phải là số nguyên >= 1."}), 400

            if raw_pos != lesson.position:
                old_pos = lesson.position
                other = session.scalar(
                    select(Lesson).where(
                        Lesson.course_id == lesson.course_id,
                        Lesson.position == raw_pos,
                    )
                )
                if other is not None:
                    # Hoán đổi vị trí qua giá trị tạm > max(position) để không đụng UNIQUE & CHECK >= 1.
                    max_pos = session.scalar(
                        select(func.max(Lesson.position)).where(
                            Lesson.course_id == lesson.course_id
                        )
                    )
                    temp_pos = int(max_pos or 0) + 1000
                    lesson.position = temp_pos
                    session.flush()
                    other.position = old_pos
                    session.flush()
                    lesson.position = raw_pos
                else:
                    lesson.position = raw_pos

        session.commit()
        session.refresh(lesson)
        return (
            jsonify(
                {
                    "message": "Cập nhật bài học thành công.",
                    "lesson": _serialize_admin_lesson(lesson),
                }
            ),
            200,
        )
    finally:
        session.close()


@admin_lessons_bp.delete("/lessons/<int:lesson_id>")
@admin_required
def delete_admin_lesson(lesson_id: int) -> tuple[Response, int]:
    """Xóa bài học và đánh lại thứ tự `position` liên tục từ 1..N cho các bài còn lại."""
    session = _get_session()
    try:
        lesson = session.scalar(select(Lesson).where(Lesson.id == lesson_id))
        if lesson is None:
            return jsonify({"error": "Không tìm thấy bài học."}), 404

        course_id = lesson.course_id
        session.delete(lesson)
        session.flush()

        remaining = session.scalars(
            select(Lesson)
            .where(Lesson.course_id == course_id)
            .order_by(Lesson.position.asc(), Lesson.id.asc())
        ).all()

        if remaining:
            # Đẩy vị trí tạm lên cao trước rồi gán lại 1..N để không bao giờ đụng UNIQUE(course_id, position).
            offset = max(item.position for item in remaining) + 1000
            for idx, item in enumerate(remaining, start=1):
                item.position = offset + idx
            session.flush()
            for idx, item in enumerate(remaining, start=1):
                item.position = idx

        session.commit()
        return jsonify({"message": "Đã xóa bài học thành công."}), 200
    finally:
        session.close()
