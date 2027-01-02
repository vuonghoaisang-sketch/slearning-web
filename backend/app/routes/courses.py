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

from app.models.course import Course, CourseStatus, CourseTopic
from app.models.lesson import Lesson

courses_bp = Blueprint("courses", __name__, url_prefix="/api/courses")

_DEFAULT_PAGE = 1
_DEFAULT_PER_PAGE = 10
_MAX_PER_PAGE = 50


def _get_session() -> Session:
    """Tạo SQLAlchemy Session từ session factory đã gắn vào Flask app."""
    session_factory: sessionmaker[Session] = current_app.extensions["db_session_factory"]
    return session_factory()


def _serialize_course(
    course: Course,
    *,
    lesson_count: int = 0,
) -> dict[str, int | str | float | None]:
    """Chuyển đối tượng Course thành JSON dùng chung cho API danh sách và chi tiết."""
    return {
        "id": course.id,
        "title": course.title,
        "description": course.description,
        "thumbnail": course.thumbnail,
        "image_url": course.thumbnail,
        "topic": course.topic,
        "lesson_count": lesson_count,
        "price": float(course.price),
    }


def _get_lesson_counts(session: Session, course_ids: list[int]) -> dict[int, int]:
    """Đếm số lượng bài học thực tế theo từng course_id từ bảng lessons."""
    if not course_ids:
        return {}
    rows = session.execute(
        select(Lesson.course_id, func.count(Lesson.id))
        .where(Lesson.course_id.in_(course_ids))
        .group_by(Lesson.course_id)
    ).all()
    return {cid: int(cnt) for cid, cnt in rows}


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


@courses_bp.get("/topics")
def list_course_topics() -> tuple[Response, int]:
    """Trả danh sách chủ đề khóa học (đọc từ PostgreSQL và giữ đủ 6 chủ đề chuẩn)."""
    session = _get_session()
    try:
        db_topics = session.scalars(
            select(Course.topic)
            .where(
                Course.status == CourseStatus.PUBLISHED,
                Course.topic.is_not(None),
                Course.topic != "",
            )
            .distinct()
        ).all()

        # Giữ thứ tự chuẩn của 6 chủ đề và bổ sung thêm chủ đề mới nếu có trong DB.
        topics: list[str] = list(CourseTopic.ALL)
        seen_lower = {item.lower() for item in topics}
        for raw_topic in db_topics:
            if not raw_topic:
                continue
            cleaned = raw_topic.strip()
            if cleaned and cleaned.lower() not in seen_lower:
                topics.append(cleaned)
                seen_lower.add(cleaned.lower())

        return jsonify({"topics": topics}), 200
    finally:
        session.close()


@courses_bp.get("")
def list_public_courses() -> tuple[Response, int]:
    """Lấy danh sách khóa học đang công khai (`PUBLISHED`), có tìm kiếm, lọc chủ đề và phân trang.

    Query parameters:
    - `search` (tùy chọn): lọc theo tên khóa học (`title`), không phân biệt hoa/thường.
    - `topic` (tùy chọn): lọc theo chủ đề khóa học (`topic`), không phân biệt hoa/thường.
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
    topic = request.args.get("topic", "").strip()

    # Luôn lọc chỉ lấy khóa học PUBLISHED để không lộ bản nháp (DRAFT) hoặc đã ẩn (ARCHIVED).
    base_query = select(Course).where(Course.status == CourseStatus.PUBLISHED)
    if search:
        safe_keyword = _escape_like_pattern(search)
        base_query = base_query.where(Course.title.ilike(f"%{safe_keyword}%", escape="\\"))
    if topic and topic.lower() != "all":
        base_query = base_query.where(func.lower(Course.topic) == topic.lower())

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

        lesson_counts = _get_lesson_counts(session, [course.id for course in rows])

        return (
            jsonify(
                {
                    "courses": [
                        _serialize_course(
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
            **_serialize_course(course, lesson_count=len(lessons)),
            "lessons": [_serialize_lesson_metadata(lesson) for lesson in lessons],
        }
        return jsonify({"course": course_data}), 200
    finally:
        session.close()
