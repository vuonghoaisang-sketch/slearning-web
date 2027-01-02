"""Kiểm thử API giỏ hàng (/api/cart) và xác nhận đăng ký (/api/cart/checkout)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import bcrypt
import jwt
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models.cart_item import CartItem
from app.models.course import Course, CourseStatus
from app.models.enrollment import Enrollment
from app.models.user import User, UserRole


def _seed_user(app: Flask, *, username: str, email: str, role: str = UserRole.USER) -> User:
    password_hash = bcrypt.hashpw(b"Password123", bcrypt.gensalt()).decode("utf-8")
    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        user = User(
            username=username,
            full_name=username,
            email=email,
            password_hash=password_hash,
            role=role,
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        return user


def _seed_course(
    app: Flask,
    *,
    title: str,
    price: Decimal = Decimal("100000.00"),
    thumbnail: str | None = "https://images.unsplash.com/photo-1542831371-29b0f74f9713",
    status: str = CourseStatus.PUBLISHED,
) -> Course:
    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        course = Course(
            title=title,
            description="Mô tả khóa học",
            thumbnail=thumbnail,
            price=price,
            status=status,
        )
        session.add(course)
        session.commit()
        session.refresh(course)
        return course


def _auth_header(app: Flask, user: User) -> dict[str, str]:
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(user.id),
            "username": user.username,
            "role": user.role,
            "iat": now,
            "exp": now + timedelta(hours=1),
        },
        str(app.config["JWT_SECRET_KEY"]),
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def test_cart_starts_empty_and_requires_user_jwt(app: Flask, client: FlaskClient) -> None:
    """Giỏ hàng ban đầu phải trống, yêu cầu JWT và chặn ADMIN (403)."""
    user = _seed_user(app, username="cart_empty", email="cart_empty@example.com")
    admin = _seed_user(
        app, username="cart_admin", email="cart_admin@example.com", role=UserRole.ADMIN
    )

    assert client.get("/api/cart").status_code == 401
    assert client.get("/api/cart", headers=_auth_header(app, admin)).status_code == 403

    response = client.get("/api/cart", headers=_auth_header(app, user))
    assert response.status_code == 200
    assert response.get_json() == {"items": [], "total_price": 0.0}


def test_cart_add_duplicate_remove_and_image_url(app: Flask, client: FlaskClient) -> None:
    """Thêm/xóa khóa học vào giỏ, chặn thêm trùng (409) và trả đúng image_url."""
    user = _seed_user(app, username="cart_u1", email="cart_u1@example.com")
    course = _seed_course(
        app,
        title="HTML và CSS",
        price=Decimal("249000.00"),
        thumbnail="https://images.unsplash.com/photo-1542831371-29b0f74f9713",
    )
    headers = _auth_header(app, user)

    add_res = client.post("/api/cart", json={"course_id": course.id}, headers=headers)
    assert add_res.status_code == 201
    assert add_res.get_json()["item"]["course"]["image_url"] == course.thumbnail

    # Không cho thêm trùng
    dup_res = client.post("/api/cart", json={"course_id": course.id}, headers=headers)
    assert dup_res.status_code == 409

    # Lấy giỏ hàng -> đúng tổng tiền và image_url
    get_res = client.get("/api/cart", headers=headers)
    assert get_res.status_code == 200
    payload = get_res.get_json()
    assert len(payload["items"]) == 1
    assert payload["total_price"] == 249000.0
    assert payload["items"][0]["course"]["image_url"] == course.thumbnail

    # Xóa khỏi giỏ -> giỏ trống trở lại
    del_res = client.delete(f"/api/cart/{course.id}", headers=headers)
    assert del_res.status_code == 200
    assert client.get("/api/cart", headers=headers).get_json() == {
        "items": [],
        "total_price": 0.0,
    }
    assert client.delete(f"/api/cart/{course.id}", headers=headers).status_code == 404


def test_cart_checkout_creates_enrollments_and_clears_cart(
    app: Flask,
    client: FlaskClient,
) -> None:
    """Xác nhận đăng ký tại giỏ tạo Enrollment, xóa khỏi giỏ và không cho đăng ký trùng."""
    user = _seed_user(app, username="cart_checkout", email="cart_checkout@example.com")
    c1 = _seed_course(app, title="Khóa 1", price=Decimal("0.00"))
    c2 = _seed_course(app, title="Khóa 2", price=Decimal("199000.00"))
    headers = _auth_header(app, user)

    # Checkout khi giỏ trống -> 400
    assert client.post("/api/cart/checkout", headers=headers).status_code == 400

    assert client.post("/api/cart", json={"course_id": c1.id}, headers=headers).status_code == 201
    assert client.post("/api/cart", json={"course_id": c2.id}, headers=headers).status_code == 201

    checkout_res = client.post(
        "/api/cart/checkout",
        json={"course_ids": [c1.id, c2.id]},
        headers=headers,
    )
    assert checkout_res.status_code == 201
    assert set(checkout_res.get_json()["enrolled_course_ids"]) == {c1.id, c2.id}

    # Giỏ hàng trống sau khi xác nhận đăng ký
    assert client.get("/api/cart", headers=headers).get_json() == {
        "items": [],
        "total_price": 0.0,
    }

    # Không cho thêm lại khóa học đã đăng ký
    assert client.post("/api/cart", json={"course_id": c1.id}, headers=headers).status_code == 409

    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        enroll_count = session.scalar(
            select(func.count(Enrollment.id)).where(Enrollment.user_id == user.id)
        )
        cart_count = session.scalar(
            select(func.count(CartItem.id)).where(CartItem.user_id == user.id)
        )
        assert enroll_count == 2
        assert cart_count == 0
