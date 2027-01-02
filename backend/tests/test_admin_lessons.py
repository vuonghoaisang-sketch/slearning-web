"""Kiểm thử API quản trị bài học (/api/admin/courses/<id>/lessons & /api/admin/lessons/<id>)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import bcrypt
import jwt
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy.orm import Session, sessionmaker

from app.models.course import Course, CourseStatus
from app.models.user import User, UserRole


def _seed_user(app: Flask, *, username: str, email: str, role: str) -> User:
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


def _seed_course(app: Flask, *, title: str) -> Course:
    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        course = Course(
            title=title,
            description="Mô tả",
            price=Decimal("0.00"),
            status=CourseStatus.PUBLISHED,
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


def test_admin_lessons_requires_admin_role(app: Flask, client: FlaskClient) -> None:
    """Chặn người chưa đăng nhập (401) và tài khoản USER thường (403)."""
    user = _seed_user(app, username="std_l", email="stdl@example.com", role=UserRole.USER)
    course = _seed_course(app, title="Khóa test quyền")

    assert client.get(f"/api/admin/courses/{course.id}/lessons").status_code == 401
    assert (
        client.get(
            f"/api/admin/courses/{course.id}/lessons",
            headers=_auth_header(app, user),
        ).status_code
        == 403
    )


def test_admin_lessons_full_crud_and_reorder(app: Flask, client: FlaskClient) -> None:
    """Admin có thể xem, thêm, sửa, đổi vị trí (swap) và xóa bài học an toàn."""
    admin = _seed_user(app, username="adm_l", email="adml@example.com", role=UserRole.ADMIN)
    headers = _auth_header(app, admin)
    course = _seed_course(app, title="Khóa test bài học")

    # 1. Ban đầu danh sách trống
    res_empty = client.get(f"/api/admin/courses/{course.id}/lessons", headers=headers)
    assert res_empty.status_code == 200
    assert res_empty.get_json() == {"lessons": []}
    assert client.get("/api/admin/courses/99999/lessons", headers=headers).status_code == 404

    # 2. Tạo 2 bài học liên tiếp -> tự gán position 1, 2
    r1 = client.post(
        f"/api/admin/courses/{course.id}/lessons",
        json={
            "title": "Bài 1",
            "content": "Nội dung bài 1",
            "video_url": "https://www.youtube.com/watch?v=AzmdwZ6e_aM",
        },
        headers=headers,
    )
    assert r1.status_code == 201
    l1 = r1.get_json()["lesson"]
    assert l1["position"] == 1
    assert l1["video_url"] == "https://www.youtube.com/watch?v=AzmdwZ6e_aM"

    r2 = client.post(
        f"/api/admin/courses/{course.id}/lessons",
        json={"title": "Bài 2", "content": "Nội dung bài 2", "video_url": None},
        headers=headers,
    )
    assert r2.status_code == 201
    l2 = r2.get_json()["lesson"]
    assert l2["position"] == 2

    # 3. Sửa tiêu đề, nội dung và hoán đổi vị trí bài 2 lên vị trí 1
    r_upd = client.put(
        f"/api/admin/lessons/{l2['id']}",
        json={"title": "Bài 2 (đã sửa)", "position": 1},
        headers=headers,
    )
    assert r_upd.status_code == 200
    assert r_upd.get_json()["lesson"]["position"] == 1

    res_list = client.get(f"/api/admin/courses/{course.id}/lessons", headers=headers)
    ordered = res_list.get_json()["lessons"]
    assert [(item["title"], item["position"]) for item in ordered] == [
        ("Bài 2 (đã sửa)", 1),
        ("Bài 1", 2),
    ]

    # 4. Xóa bài ở vị trí 1 -> bài còn lại tự chuẩn hóa về vị trí 1
    r_del = client.delete(f"/api/admin/lessons/{l2['id']}", headers=headers)
    assert r_del.status_code == 200

    res_after = client.get(f"/api/admin/courses/{course.id}/lessons", headers=headers)
    remaining = res_after.get_json()["lessons"]
    assert [(item["title"], item["position"]) for item in remaining] == [("Bài 1", 1)]
    assert client.delete(f"/api/admin/lessons/{l2['id']}", headers=headers).status_code == 404
