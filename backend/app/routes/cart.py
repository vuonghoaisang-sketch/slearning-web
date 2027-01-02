"""Các API giỏ hàng khóa học và xác nhận đăng ký (checkout) dành cho USER.

- `GET /api/cart`: lấy danh sách khóa học trong giỏ hàng hiện tại kèm tổng tiền.
- `POST /api/cart`: thêm một khóa học PUBLISHED vào giỏ hàng (không thêm trùng / đã đăng ký).
- `DELETE /api/cart/<course_id>`: xóa một khóa học khỏi giỏ hàng.
- `POST /api/cart/checkout`: xác nhận đăng ký các khóa học đã chọn trong giỏ (tạo Enrollment).
"""

from __future__ import annotations

from flask import Blueprint, Response, current_app, g, jsonify, request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.models.cart_item import CartItem
from app.models.course import Course, CourseStatus
from app.models.enrollment import Enrollment
from app.models.user import User, UserRole
from app.routes.courses import _get_lesson_counts, _serialize_course
from app.utils.auth import roles_required

cart_bp = Blueprint("cart", __name__, url_prefix="/api/cart")


def _get_session() -> Session:
    """Tạo SQLAlchemy Session từ session factory đã gắn vào Flask app."""
    session_factory: sessionmaker[Session] = current_app.extensions["db_session_factory"]
    return session_factory()


def _serialize_cart_item(
    item: CartItem,
    course: Course,
    *,
    lesson_count: int = 0,
) -> dict[str, object]:
    """Chuyển bản ghi CartItem kèm thông tin khóa học thành JSON chuẩn."""
    return {
        "id": item.id,
        "course_id": item.course_id,
        "added_at": item.added_at.isoformat(),
        "course": _serialize_course(course, lesson_count=lesson_count),
    }


@cart_bp.get("")
@roles_required(UserRole.USER)
def get_cart() -> tuple[Response, int]:
    """Trả về giỏ hàng thực tế của USER hiện tại (rỗng ban đầu)."""
    current_user: User = g.current_user

    session = _get_session()
    try:
        rows = session.execute(
            select(CartItem, Course)
            .join(Course, CartItem.course_id == Course.id)
            .where(
                CartItem.user_id == current_user.id,
                Course.status == CourseStatus.PUBLISHED,
            )
            .order_by(CartItem.added_at.desc(), CartItem.id.desc())
        ).all()

        lesson_counts = _get_lesson_counts(session, [course.id for _, course in rows])
        items = [
            _serialize_cart_item(
                item,
                course,
                lesson_count=lesson_counts.get(course.id, 0),
            )
            for item, course in rows
        ]
        total_price = sum(float(course.price) for _, course in rows)
        return jsonify({"items": items, "total_price": total_price}), 200
    finally:
        session.close()


@cart_bp.post("")
@roles_required(UserRole.USER)
def add_to_cart() -> tuple[Response, int]:
    """Thêm khóa học PUBLISHED vào giỏ hàng nếu chưa đăng ký và chưa nằm trong giỏ."""
    current_user: User = g.current_user
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Dữ liệu gửi lên phải là JSON hợp lệ."}), 400

    raw_course_id = data.get("course_id")
    if isinstance(raw_course_id, bool) or not isinstance(raw_course_id, int):
        return jsonify({"error": "Vui lòng cung cấp course_id hợp lệ."}), 400

    session = _get_session()
    try:
        course = session.scalar(
            select(Course).where(
                Course.id == raw_course_id,
                Course.status == CourseStatus.PUBLISHED,
            )
        )
        if course is None:
            return jsonify({"error": "Không tìm thấy khóa học."}), 404

        already_enrolled = session.scalar(
            select(Enrollment.id).where(
                Enrollment.user_id == current_user.id,
                Enrollment.course_id == course.id,
            )
        )
        if already_enrolled is not None:
            return jsonify({"error": "Bạn đã đăng ký khóa học này rồi."}), 409

        existing_item = session.scalar(
            select(CartItem.id).where(
                CartItem.user_id == current_user.id,
                CartItem.course_id == course.id,
            )
        )
        if existing_item is not None:
            return jsonify({"error": "Khóa học này đã có trong giỏ hàng."}), 409

        cart_item = CartItem(user_id=current_user.id, course_id=course.id)
        session.add(cart_item)
        session.commit()
        session.refresh(cart_item)

        lesson_counts = _get_lesson_counts(session, [course.id])
        return (
            jsonify(
                {
                    "message": "Đã thêm khóa học vào giỏ hàng.",
                    "item": _serialize_cart_item(
                        cart_item,
                        course,
                        lesson_count=lesson_counts.get(course.id, 0),
                    ),
                }
            ),
            201,
        )
    except IntegrityError:
        session.rollback()
        return jsonify({"error": "Khóa học này đã có trong giỏ hàng."}), 409
    finally:
        session.close()


@cart_bp.delete("/<int:course_id>")
@roles_required(UserRole.USER)
def remove_from_cart(course_id: int) -> tuple[Response, int]:
    """Xóa một khóa học khỏi giỏ hàng của USER hiện tại."""
    current_user: User = g.current_user

    session = _get_session()
    try:
        cart_item = session.scalar(
            select(CartItem).where(
                CartItem.user_id == current_user.id,
                CartItem.course_id == course_id,
            )
        )
        if cart_item is None:
            return jsonify({"error": "Khóa học không có trong giỏ hàng."}), 404

        session.delete(cart_item)
        session.commit()
        return jsonify({"message": "Đã xóa khóa học khỏi giỏ hàng."}), 200
    finally:
        session.close()


@cart_bp.post("/checkout")
@roles_required(UserRole.USER)
def checkout_cart() -> tuple[Response, int]:
    """Xác nhận đăng ký các khóa học đã chọn trong giỏ hàng (tạo Enrollment và xóa khỏi giỏ)."""
    current_user: User = g.current_user
    data = request.get_json(silent=True)
    selected_ids: list[int] | None = None

    if isinstance(data, dict) and "course_ids" in data and data["course_ids"] is not None:
        raw_ids = data["course_ids"]
        if not isinstance(raw_ids, list) or not all(
            isinstance(x, int) and not isinstance(x, bool) for x in raw_ids
        ):
            return jsonify({"error": "Danh sách course_ids không hợp lệ."}), 400
        selected_ids = list(dict.fromkeys(raw_ids))

    session = _get_session()
    try:
        query = (
            select(CartItem, Course)
            .join(Course, CartItem.course_id == Course.id)
            .where(
                CartItem.user_id == current_user.id,
                Course.status == CourseStatus.PUBLISHED,
            )
        )
        if selected_ids is not None:
            if not selected_ids:
                return jsonify({"error": "Giỏ hàng trống hoặc chưa chọn khóa học nào."}), 400
            query = query.where(CartItem.course_id.in_(selected_ids))

        rows = session.execute(query).all()
        if not rows:
            return jsonify({"error": "Giỏ hàng trống hoặc chưa chọn khóa học nào."}), 400

        enrolled_course_ids: list[int] = []
        for cart_item, course in rows:
            existing_enrollment = session.scalar(
                select(Enrollment.id).where(
                    Enrollment.user_id == current_user.id,
                    Enrollment.course_id == course.id,
                )
            )
            if existing_enrollment is None:
                session.add(Enrollment(user_id=current_user.id, course_id=course.id))
                enrolled_course_ids.append(course.id)
            session.delete(cart_item)

        if not enrolled_course_ids:
            session.commit()
            return jsonify({"error": "Bạn đã đăng ký các khóa học này rồi."}), 409

        session.commit()
        return (
            jsonify(
                {
                    "message": "Đăng ký khóa học thành công.",
                    "enrolled_course_ids": enrolled_course_ids,
                }
            ),
            201,
        )
    except IntegrityError:
        session.rollback()
        return jsonify({"error": "Bạn đã đăng ký khóa học này rồi."}), 409
    finally:
        session.close()
