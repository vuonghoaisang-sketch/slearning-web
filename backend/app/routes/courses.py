"""Các API công khai phục vụ xem danh sách và chi tiết khóa học.

Hai endpoint này dùng chung cho cả Website và ứng dụng Flutter (không yêu cầu đăng nhập):
- `GET /api/courses`: danh sách khóa học `status = PUBLISHED`, có tìm kiếm và phân trang.
- `GET /api/courses/<id>`: chi tiết khóa học đã công khai kèm metadata bài học.

Lưu ý bảo mật dữ liệu:
- Chỉ trả khóa học có trạng thái `PUBLISHED` (ẩn `DRAFT` và `ARCHIVED`).
- Không trả trường nội bộ `status`, `created_at` hay dữ liệu đăng ký.
- Ở API chi tiết khóa học, chỉ trả metadata bài học (`id`, `title`, `position`),
  tuyệt đối không trả `content` và `video_url` khi chưa kiểm tra quyền đăng ký khóa học.
"""

from __future__ import annotations

import math

from flask import Blueprint, Response, current_app, jsonify, request
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models.course import Course, CourseStatus
from app.models.lesson import Lesson

courses_bp = Blueprint("courses", __name__, url_prefix="/api/courses")

_DEFAULT_PAGE = 1
_DEFAULT_PER_PAGE = 10
_MAX_PER_PAGE = 50


def _get_session() -> Session:
    """Tạo SQLAlchemy Session từ session factory đã gắn vào Flask app."""
    session_factory: sessionmaker[Session] = current_app.extensions["db_session_factory"]
    return session_factory()


def _serialize_course(course: Course) -> dict[str, int | str | float | None]:
    """Chuyển đối tượng Course thành JSON dùng chung cho API danh sách và chi tiết."""
    return {
        "id": course.id,
        "title": course.title,
        "description": course.description,
        "thumbnail": course.thumbnail,
        "price": float(course.price),
    }


def _serialize_lesson_metadata(lesson: Lesson) -> dict[str, int | str]:
    """Chỉ trả thông tin cơ bản của bài học, không lộ nội dung học hoặc đường dẫn video."""
    return {
        "id": lesson.id,
        "title": lesson.title,
        "position": lesson.position,
    }


def _parse_positive_int(raw_value: str | None, default: int) -> int | None:
    """Đọc tham số phân trang dạng số nguyên dương; trả None nếu giá trị không hợp lệ."""
    if raw_value is None or raw_value.strip() == "":
        return default
    try:
        value = int(raw_value)
    except ValueError:
        return None
    if value < 1:
        return None
    return value


def _escape_like_pattern(keyword: str) -> str:
    """Thoát các ký tự đại diện SQL LIKE (%, _, \\) để tìm kiếm đúng theo từ khóa người dùng."""
    return keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@courses_bp.get("")
def list_public_courses() -> tuple[Response, int]:
    """Lấy danh sách khóa học đang công khai (`PUBLISHED`), có tìm kiếm và phân trang.

    Query parameters:
    - `search` (tùy chọn): lọc theo tên khóa học (`title`), không phân biệt hoa/thường.
    - `page` (tùy chọn, mặc định 1): số trang (>= 1).
    - `per_page` (tùy chọn, mặc định 10, tối đa 50): số khóa học mỗi trang.
    """
    page = _parse_positive_int(request.args.get("page"), _DEFAULT_PAGE)
    if page is None:
        return jsonify({"error": "Tham số page phải là số nguyên lớn hơn hoặc bằng 1."}), 400

    per_page = _parse_positive_int(request.args.get("per_page"), _DEFAULT_PER_PAGE)
    if per_page is None or per_page > _MAX_PER_PAGE:
        return (
            jsonify(
                {
                    "error": (
                        f"Tham số per_page phải là số nguyên từ 1 đến {_MAX_PER_PAGE}."
                    )
                }
            ),
            400,
        )

    search = request.args.get("search", "").strip()

    # Luôn lọc chỉ lấy khóa học PUBLISHED để không lộ bản nháp (DRAFT) hoặc đã ẩn (ARCHIVED).
    base_query = select(Course).where(Course.status == CourseStatus.PUBLISHED)
    if search:
        safe_keyword = _escape_like_pattern(search)
        base_query = base_query.where(Course.title.ilike(f"%{safe_keyword}%", escape="\\"))

    session = _get_session()
    try:
        total = int(
            session.scalar(select(func.count()).select_from(base_query.subquery())) or 0
        )
        pages = math.ceil(total / per_page) if total > 0 else 0

        # Sắp xếp mới nhất trước và dùng id làm tiêu chí phụ để thứ tự trang luôn ổn định.
        rows = session.scalars(
            base_query.order_by(Course.created_at.desc(), Course.id.desc())
            .offset((page - 1) * per_page)
            .limit(per_page)
        ).all()

        return (
            jsonify(
                {
                    "courses": [_serialize_course(course) for course in rows],
                    "pagination": {
                        "page": page,
                        "per_page": per_page,
                        "total": total,
                        "pages": pages,
                    },
                }
            ),
            200,
        )
    finally:
        session.close()


@courses_bp.get("/<int:course_id>")
def get_public_course_detail(course_id: int) -> tuple[Response, int]:
    """Lấy thông tin chi tiết một khóa học công khai kèm danh sách metadata bài học."""
    session = _get_session()
    try:
        # Không phân biệt "không tồn tại" và "chưa công khai" để tránh lộ sự tồn tại của bản nháp.
        course = session.scalar(
            select(Course).where(
                Course.id == course_id,
                Course.status == CourseStatus.PUBLISHED,
            )
        )
        if course is None:
            return jsonify({"error": "Không tìm thấy khóa học."}), 404

        lessons = session.scalars(
            select(Lesson)
            .where(Lesson.course_id == course.id)
            .order_by(Lesson.position.asc())
        ).all()

        course_data: dict[str, object] = {
            **_serialize_course(course),
            "lessons": [_serialize_lesson_metadata(lesson) for lesson in lessons],
        }
        return jsonify({"course": course_data}), 200
    finally:
        session.close()
