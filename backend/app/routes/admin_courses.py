"""API quản trị khóa học dành riêng cho tài khoản ADMIN.

Các endpoint hiện có:
- `GET /api/admin/courses`: danh sách tất cả khóa học (`DRAFT`, `PUBLISHED`, `ARCHIVED`).
- `POST /api/admin/courses`: tạo khóa học mới với trạng thái mặc định `DRAFT`.
- `PUT /api/admin/courses/<int:course_id>`: cập nhật từng phần thông tin khóa học.
- `DELETE /api/admin/courses/<int:course_id>`: ẩn khóa học (`ARCHIVED`), không xóa dữ liệu.

Nguyên tắc phân quyền và bảo mật dữ liệu:
- Bắt buộc JWT hợp lệ và role `ADMIN` (thông qua `@admin_required`).
- Khi tạo mới, backend luôn tự gán `status = DRAFT`, bỏ qua `status`, `id`, `created_at`.
- Khi cập nhật, chỉ chấp nhận các trường cho phép (`title`, `description`, `thumbnail`,
  `price`, `status`); không cho phép sửa `id`, `created_at` hoặc trường ngoài danh sách.
"""

from __future__ import annotations

import math
from decimal import Decimal, InvalidOperation

from flask import Blueprint, Response, current_app, jsonify, request
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models.course import Course, CourseStatus
from app.routes.courses import (
    _DEFAULT_PAGE,
    _DEFAULT_PER_PAGE,
    _MAX_PER_PAGE,
    _get_lesson_counts,
    _parse_positive_int,
    _serialize_course,
)
from app.utils.auth import admin_required

admin_courses_bp = Blueprint("admin_courses", __name__, url_prefix="/api/admin/courses")

_TITLE_MAX_LENGTH = 200
_THUMBNAIL_MAX_LENGTH = 500
_TOPIC_MAX_LENGTH = 50
_MAX_PRICE = Decimal("9999999999.99")


def _get_session() -> Session:
    """Tạo SQLAlchemy Session từ session factory đã gắn vào Flask app."""
    session_factory: sessionmaker[Session] = current_app.extensions["db_session_factory"]
    return session_factory()


def _serialize_admin_course(course: Course, *, lesson_count: int = 0) -> dict[str, object]:
    """Chuyển Course thành JSON cho API quản trị (có kèm status và created_at)."""
    return {
        **_serialize_course(course, lesson_count=lesson_count),
        "status": course.status,
        "created_at": course.created_at.isoformat(),
    }


def _parse_topic(raw_topic: object) -> tuple[str | None, str | None]:
    """Kiểm tra chủ đề khóa học (chuỗi <= 50 ký tự hoặc null)."""
    if raw_topic is None:
        return None, None
    if not isinstance(raw_topic, str):
        return None, "Chủ đề khóa học (topic) phải là chuỗi hoặc null."
    cleaned = raw_topic.strip()
    if len(cleaned) > _TOPIC_MAX_LENGTH:
        return None, f"Chủ đề khóa học không được vượt quá {_TOPIC_MAX_LENGTH} ký tự."
    return (cleaned or None), None


def _parse_title(raw_title: object) -> tuple[str | None, str | None]:
    """Kiểm tra tên khóa học bắt buộc, không rỗng và tối đa 200 ký tự."""
    if not isinstance(raw_title, str):
        return None, "Vui lòng nhập title hợp lệ."
    title = raw_title.strip()
    if not title:
        return None, "Tên khóa học (title) không được để trống."
    if len(title) > _TITLE_MAX_LENGTH:
        return None, f"Tên khóa học không được vượt quá {_TITLE_MAX_LENGTH} ký tự."
    return title, None


def _parse_thumbnail(raw_thumbnail: object) -> tuple[str | None, str | None]:
    """Kiểm tra đường dẫn ảnh bìa (chuỗi <= 500 ký tự hoặc null)."""
    if raw_thumbnail is None:
        return None, None
    if not isinstance(raw_thumbnail, str):
        return None, "Ảnh bìa (thumbnail) phải là chuỗi hoặc null."
    cleaned = raw_thumbnail.strip()
    if len(cleaned) > _THUMBNAIL_MAX_LENGTH:
        return None, f"Đường dẫn ảnh bìa không được vượt quá {_THUMBNAIL_MAX_LENGTH} ký tự."
    return (cleaned or None), None


def _parse_price(raw_price: object, *, allow_default: bool = True) -> Decimal | None:
    """Kiểm tra và chuyển giá khóa học sang Decimal không âm hợp lệ cho Numeric(12, 2)."""
    if raw_price is None or raw_price == "":
        return Decimal("0.00") if allow_default else None
    # bool là lớp con của int trong Python nên phải loại trừ riêng để tránh True -> 1.
    if isinstance(raw_price, bool) or not isinstance(raw_price, int | float | str):
        return None
    try:
        price = Decimal(str(raw_price).strip())
    except InvalidOperation:
        return None
    if not price.is_finite() or price < 0 or price > _MAX_PRICE:
        return None
    return price.quantize(Decimal("0.01"))


@admin_courses_bp.get("")
@admin_required
def list_admin_courses() -> tuple[Response, int]:
    """Lấy danh sách tất cả khóa học (`DRAFT`, `PUBLISHED`, `ARCHIVED`) cho `ADMIN`.

    Bảng `courses` hiện chưa có cột `updated_at`, vì vậy sắp xếp ổn định theo
    `created_at` giảm dần rồi `id` giảm dần để ưu tiên các khóa học mới nhất.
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

    session = _get_session()
    try:
        total = int(session.scalar(select(func.count(Course.id))) or 0)
        pages = math.ceil(total / per_page) if total > 0 else 0

        rows = session.scalars(
            select(Course)
            .order_by(Course.created_at.desc(), Course.id.desc())
            .offset((page - 1) * per_page)
            .limit(per_page)
        ).all()

        lesson_counts = _get_lesson_counts(session, [course.id for course in rows])

        return (
            jsonify(
                {
                    "courses": [
                        _serialize_admin_course(
                            course,
                            lesson_count=lesson_counts.get(course.id, 0),
                        )
                        for course in rows
                    ],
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


@admin_courses_bp.post("")
@admin_required
def create_course() -> tuple[Response, int]:
    """Tạo khóa học mới (`status = DRAFT`) do tài khoản `ADMIN` thực hiện."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Dữ liệu gửi lên phải là JSON hợp lệ."}), 400

    title, title_error = _parse_title(data.get("title"))
    if title_error is not None or title is None:
        return jsonify({"error": title_error}), 400

    raw_description = data.get("description")
    if raw_description is None:
        description = ""
    elif isinstance(raw_description, str):
        description = raw_description.strip()
    else:
        return jsonify({"error": "Mô tả khóa học (description) phải là chuỗi."}), 400

    raw_thumbnail = data.get("thumbnail") if "thumbnail" in data else data.get("image_url")
    thumbnail, thumbnail_error = _parse_thumbnail(raw_thumbnail)
    if thumbnail_error is not None:
        return jsonify({"error": thumbnail_error}), 400

    topic, topic_error = _parse_topic(data.get("topic"))
    if topic_error is not None:
        return jsonify({"error": topic_error}), 400

    price = _parse_price(data.get("price"), allow_default=True)
    if price is None:
        return jsonify({"error": "Giá khóa học (price) phải là số hợp lệ và không âm."}), 400

    # Luôn đặt status = DRAFT; bỏ qua id, created_at hoặc status nếu client gửi kèm.
    course = Course(
        title=title,
        description=description,
        thumbnail=thumbnail,
        topic=topic,
        price=price,
        status=CourseStatus.DRAFT,
    )

    session = _get_session()
    try:
        session.add(course)
        session.commit()
        session.refresh(course)
        return (
            jsonify(
                {
                    "message": "Tạo khóa học thành công.",
                    "course": _serialize_admin_course(course),
                }
            ),
            201,
        )
    finally:
        session.close()


@admin_courses_bp.put("/<int:course_id>")
@admin_required
def update_course(course_id: int) -> tuple[Response, int]:
    """Cập nhật từng phần thông tin khóa học; trường nào không gửi thì giữ nguyên."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Dữ liệu gửi lên phải là JSON hợp lệ."}), 400

    session = _get_session()
    try:
        course = session.scalar(select(Course).where(Course.id == course_id))
        if course is None:
            return jsonify({"error": "Không tìm thấy khóa học."}), 404

        if "title" in data:
            title, title_error = _parse_title(data["title"])
            if title_error is not None or title is None:
                return jsonify({"error": title_error}), 400
            course.title = title

        if "description" in data:
            raw_description = data["description"]
            if not isinstance(raw_description, str):
                return jsonify({"error": "Mô tả khóa học (description) phải là chuỗi."}), 400
            course.description = raw_description.strip()

        if "thumbnail" in data or "image_url" in data:
            raw_thumb = data["thumbnail"] if "thumbnail" in data else data["image_url"]
            thumbnail, thumbnail_error = _parse_thumbnail(raw_thumb)
            if thumbnail_error is not None:
                return jsonify({"error": thumbnail_error}), 400
            course.thumbnail = thumbnail

        if "topic" in data:
            topic, topic_error = _parse_topic(data["topic"])
            if topic_error is not None:
                return jsonify({"error": topic_error}), 400
            course.topic = topic

        if "price" in data:
            price = _parse_price(data["price"], allow_default=False)
            if price is None:
                return (
                    jsonify({"error": "Giá khóa học (price) phải là số hợp lệ và không âm."}),
                    400,
                )
            course.price = price

        if "status" in data:
            raw_status = data["status"]
            if not isinstance(raw_status, str) or raw_status not in CourseStatus.ALL:
                return (
                    jsonify(
                        {
                            "error": (
                                "Trạng thái (status) chỉ chấp nhận DRAFT, PUBLISHED hoặc ARCHIVED."
                            )
                        }
                    ),
                    400,
                )
            course.status = raw_status

        # Bỏ qua id, created_at và mọi trường ngoài danh sách cho phép.
        session.commit()
        session.refresh(course)
        return (
            jsonify(
                {
                    "message": "Cập nhật khóa học thành công.",
                    "course": _serialize_admin_course(course),
                }
            ),
            200,
        )
    finally:
        session.close()


@admin_courses_bp.delete("/<int:course_id>")
@admin_required
def archive_course(course_id: int) -> tuple[Response, int]:
    """Ẩn khóa học bằng cách chuyển `status` sang `ARCHIVED` (không xóa cứng khỏi database).

    Vì sao không dùng `session.delete(course)`?
    Để bảo toàn toàn bộ lịch sử bài học (`lessons`), đăng ký (`enrollments`) và
    tiến độ học tập (`lesson_progress`) liên quan đến khóa học này.
    """
    session = _get_session()
    try:
        course = session.scalar(select(Course).where(Course.id == course_id))
        if course is None:
            return jsonify({"error": "Không tìm thấy khóa học."}), 404

        if course.status == CourseStatus.ARCHIVED:
            return (
                jsonify(
                    {
                        "message": "Khóa học đã được ẩn trước đó.",
                        "course": _serialize_admin_course(course),
                    }
                ),
                200,
            )

        course.status = CourseStatus.ARCHIVED
        session.commit()
        session.refresh(course)
        return (
            jsonify(
                {
                    "message": "Đã ẩn khóa học thành công.",
                    "course": _serialize_admin_course(course),
                }
            ),
            200,
        )
    finally:
        session.close()
