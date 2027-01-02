"""Các API đăng ký khóa học (giả lập) và xem danh sách khóa học đã đăng ký.

Hai endpoint này chỉ dành cho tài khoản người học (`role = USER`):
- `POST /api/courses/<id>/enroll`: đăng ký một khóa học có `status = PUBLISHED`.
- `GET /api/my-courses`: lấy danh sách các khóa học mà người dùng hiện tại đã đăng ký.

Nguyên tắc an toàn dữ liệu:
- Luôn lấy người dùng hiện tại từ `g.current_user` (đã xác thực JWT và đọc từ database),
  tuyệt đối không nhận `user_id` từ body, query string hay header.
- Không tích hợp thanh toán thật và không tạo bảng `purchases` trùng lặp với `enrollments`.
- Tận dụng ràng buộc `UNIQUE(user_id, course_id)` (`uq_enrollments_user_course`) trong DB
  để tránh tạo bản ghi đăng ký trùng khi có hai request gửi đồng thời.
"""

from __future__ import annotations

from flask import Blueprint, Response, current_app, g, jsonify
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.models.course import Course, CourseStatus
from app.models.enrollment import Enrollment
from app.models.lesson import Lesson
from app.models.lesson_progress import LessonProgress
from app.models.user import User, UserRole
from app.routes.courses import _serialize_course
from app.utils.auth import roles_required

enrollments_bp = Blueprint("enrollments", __name__, url_prefix="/api")

_DUPLICATE_ENROLLMENT_MESSAGE = "Bạn đã đăng ký khóa học này rồi."


def _get_session() -> Session:
    """Tạo SQLAlchemy Session từ session factory đã gắn vào Flask app."""
    session_factory: sessionmaker[Session] = current_app.extensions["db_session_factory"]
    return session_factory()


def _serialize_enrollment(enrollment: Enrollment) -> dict[str, int | str]:
    """Chuyển bản ghi Enrollment thành JSON cơ bản, không trả thông tin nội bộ của user."""
    return {
        "id": enrollment.id,
        "course_id": enrollment.course_id,
        "enrolled_at": enrollment.enrolled_at.isoformat(),
    }


@enrollments_bp.post("/courses/<int:course_id>/enroll")
@roles_required(UserRole.USER)
def enroll_course(course_id: int) -> tuple[Response, int]:
    """Đăng ký mô phỏng một khóa học công khai cho người học hiện tại (`USER`)."""
    # Luôn lấy user từ JWT đã xác thực trong database, bỏ qua mọi user_id client gửi kèm.
    current_user: User = g.current_user

    session = _get_session()
    try:
        # Không phân biệt "không tồn tại" và "chưa công khai" để tránh lộ bản nháp.
        course = session.scalar(
            select(Course).where(
                Course.id == course_id,
                Course.status == CourseStatus.PUBLISHED,
            )
        )
        if course is None:
            return jsonify({"error": "Không tìm thấy khóa học."}), 404

        existing = session.scalar(
            select(Enrollment.id).where(
                Enrollment.user_id == current_user.id,
                Enrollment.course_id == course.id,
            )
        )
        if existing is not None:
            return jsonify({"error": _DUPLICATE_ENROLLMENT_MESSAGE}), 409

        enrollment = Enrollment(user_id=current_user.id, course_id=course.id)
        session.add(enrollment)
        session.commit()
        session.refresh(enrollment)

        return (
            jsonify(
                {
                    "message": "Đăng ký khóa học thành công.",
                    "enrollment": _serialize_enrollment(enrollment),
                }
            ),
            201,
        )
    except IntegrityError:
        # Xử lý trường hợp hai request đăng ký gửi gần như đồng thời và đụng unique constraint.
        session.rollback()
        return jsonify({"error": _DUPLICATE_ENROLLMENT_MESSAGE}), 409
    finally:
        session.close()


@enrollments_bp.get("/my-courses")
@roles_required(UserRole.USER)
def list_my_courses() -> tuple[Response, int]:
    """Trả danh sách khóa học mà tài khoản `USER` hiện tại đã đăng ký (kèm tiến độ học)."""
    current_user: User = g.current_user

    session = _get_session()
    try:
        rows = session.execute(
            select(Enrollment, Course)
            .join(Course, Enrollment.course_id == Course.id)
            .where(Enrollment.user_id == current_user.id)
            .order_by(Enrollment.enrolled_at.desc(), Enrollment.id.desc())
        ).all()

        course_ids = [course.id for _, course in rows]
        total_by_course: dict[int, int] = {}
        completed_by_course: dict[int, int] = {}

        if course_ids:
            # Đếm tổng số bài học thực tế của từng khóa học đã đăng ký.
            total_rows = session.execute(
                select(Lesson.course_id, func.count(Lesson.id))
                .where(Lesson.course_id.in_(course_ids))
                .group_by(Lesson.course_id)
            ).all()
            total_by_course = {cid: int(cnt) for cid, cnt in total_rows}

            # Đếm số bài học đã hoàn thành của user hiện tại trong từng khóa học.
            completed_rows = session.execute(
                select(Lesson.course_id, func.count(LessonProgress.id))
                .join(Lesson, LessonProgress.lesson_id == Lesson.id)
                .where(
                    Lesson.course_id.in_(course_ids),
                    LessonProgress.user_id == current_user.id,
                    LessonProgress.is_completed.is_(True),
                )
                .group_by(Lesson.course_id)
            ).all()
            completed_by_course = {cid: int(cnt) for cid, cnt in completed_rows}

        courses_data: list[dict[str, object]] = []
        for enrollment, course in rows:
            total_lessons = total_by_course.get(course.id, 0)
            completed_lessons = completed_by_course.get(course.id, 0)
            progress_percent = (
                round((completed_lessons * 100) / total_lessons) if total_lessons > 0 else 0
            )
            courses_data.append(
                {
                    **_serialize_course(course, lesson_count=total_lessons),
                    "total_lessons": total_lessons,
                    "completed_lessons": completed_lessons,
                    "progress_percent": progress_percent,
                    "enrollment": {
                        "id": enrollment.id,
                        "enrolled_at": enrollment.enrolled_at.isoformat(),
                    },
                }
            )

        return jsonify({"courses": courses_data}), 200
    finally:
        session.close()
