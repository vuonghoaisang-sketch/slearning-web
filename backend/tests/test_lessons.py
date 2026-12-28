"""Kiểm thử API xem nội dung bài học (GET /api/lessons/<lesson_id>)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import bcrypt
import jwt
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy.orm import Session, sessionmaker

from app.models.course import Course, CourseStatus
from app.models.enrollment import Enrollment
from app.models.lesson import Lesson
from app.models.user import User, UserRole


def _seed_user(
    app: Flask,
    *,
    username: str,
    email: str,
    role: str = UserRole.USER,
) -> User:
    """Tạo nhanh tài khoản mẫu trong SQLite test."""
    password_hash = bcrypt.hashpw(b"MatKhauManh123", bcrypt.gensalt()).decode("utf-8")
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


def _seed_course_with_lesson(
    app: Flask,
    *,
    course_title: str,
    lesson_title: str = "Bài học đầu tiên",
    content: str = "Nội dung bài học chi tiết",
    video_url: str | None = "https://example.com/lesson-video",
    position: int = 1,
    status: str = CourseStatus.PUBLISHED,
) -> tuple[Course, Lesson]:
    """Tạo nhanh một khóa học kèm một bài học mẫu trong SQLite test."""
    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        course = Course(
            title=course_title,
            description="Mô tả khóa học",
            price=Decimal("0.00"),
            status=status,
        )
        session.add(course)
        session.flush()

        lesson = Lesson(
            course_id=course.id,
            title=lesson_title,
            content=content,
            video_url=video_url,
            position=position,
        )
        session.add(lesson)
        session.commit()
        session.refresh(course)
        session.refresh(lesson)
        return course, lesson


def _enroll_user(app: Flask, *, user_id: int, course_id: int) -> None:
    """Ghi trực tiếp bản ghi đăng ký khóa học cho user trong SQLite test."""
    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        session.add(Enrollment(user_id=user_id, course_id=course_id))
        session.commit()


def _auth_header(app: Flask, user: User) -> dict[str, str]:
    """Tạo header Authorization Bearer JWT hợp lệ cho user."""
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


def test_get_lesson_requires_valid_token(app: Flask, client: FlaskClient) -> None:
    """Không gửi token hoặc token không hợp lệ đều phải trả HTTP 401."""
    _, lesson = _seed_course_with_lesson(app, course_title="Python cơ bản")

    assert client.get(f"/api/lessons/{lesson.id}").status_code == 401
    assert (
        client.get(
            f"/api/lessons/{lesson.id}",
            headers={"Authorization": "Bearer invalid.jwt.token"},
        ).status_code
        == 401
    )


def test_get_lesson_not_found_returns_404(app: Flask, client: FlaskClient) -> None:
    """lesson_id không tồn tại phải trả HTTP 404."""
    user = _seed_user(app, username="hocvien01", email="hv01@example.com")

    response = client.get("/api/lessons/99999", headers=_auth_header(app, user))
    assert response.status_code == 404


def test_get_lesson_unenrolled_user_returns_403(app: Flask, client: FlaskClient) -> None:
    """USER chưa đăng ký khóa học chứa bài học phải bị từ chối với HTTP 403."""
    user = _seed_user(app, username="hocvien02", email="hv02@example.com")
    _, lesson = _seed_course_with_lesson(app, course_title="Flask cơ bản")

    response = client.get(f"/api/lessons/{lesson.id}", headers=_auth_header(app, user))
    assert response.status_code == 403


def test_get_lesson_enrolled_user_returns_full_content(app: Flask, client: FlaskClient) -> None:
    """USER đã đăng ký khóa học nhận HTTP 200 kèm đủ nội dung và video_url của bài học."""
    user = _seed_user(app, username="hocvien03", email="hv03@example.com")
    course, lesson = _seed_course_with_lesson(
        app,
        course_title="PostgreSQL cơ bản",
        lesson_title="Bài 1: SELECT",
        content="Hướng dẫn truy vấn SELECT cơ bản",
        video_url="https://example.com/sql-select",
        position=1,
    )
    _enroll_user(app, user_id=user.id, course_id=course.id)

    response = client.get(f"/api/lessons/{lesson.id}", headers=_auth_header(app, user))

    assert response.status_code == 200
    assert response.get_json() == {
        "lesson": {
            "id": lesson.id,
            "course_id": course.id,
            "title": "Bài 1: SELECT",
            "content": "Hướng dẫn truy vấn SELECT cơ bản",
            "video_url": "https://example.com/sql-select",
            "position": 1,
        }
    }


def test_get_lesson_admin_returns_403(app: Flask, client: FlaskClient) -> None:
    """Tài khoản ADMIN không được phép gọi API xem nội dung bài học trong MVP."""
    admin = _seed_user(app, username="admin01", email="admin01@example.com", role=UserRole.ADMIN)
    _, lesson = _seed_course_with_lesson(app, course_title="Docker cơ bản")

    response = client.get(f"/api/lessons/{lesson.id}", headers=_auth_header(app, admin))
    assert response.status_code == 403


def test_user_only_accesses_lessons_of_enrolled_course(app: Flask, client: FlaskClient) -> None:
    """USER đã đăng ký khóa A chỉ xem được bài học khóa A, không xem được bài học khóa B."""
    user_a = _seed_user(app, username="user_a", email="a@example.com")
    user_b = _seed_user(app, username="user_b", email="b@example.com")
    course_a, lesson_a = _seed_course_with_lesson(app, course_title="Khóa A")
    course_b, lesson_b = _seed_course_with_lesson(app, course_title="Khóa B")

    _enroll_user(app, user_id=user_a.id, course_id=course_a.id)
    _enroll_user(app, user_id=user_b.id, course_id=course_b.id)

    headers_a = _auth_header(app, user_a)
    assert client.get(f"/api/lessons/{lesson_a.id}", headers=headers_a).status_code == 200
    # Cố gửi user_id của User B qua query/header vẫn bị từ chối vì luôn dùng g.current_user.
    assert (
        client.get(
            f"/api/lessons/{lesson_b.id}?user_id={user_b.id}",
            headers={**headers_a, "X-User-Id": str(user_b.id)},
        ).status_code
        == 403
    )


def test_public_course_apis_do_not_expose_lesson_content_or_video_url(
    app: Flask,
    client: FlaskClient,
) -> None:
    """API công khai danh sách và chi tiết khóa học không được lộ content hay video_url."""
    course, _ = _seed_course_with_lesson(
        app,
        course_title="Bảo mật Web",
        content="Nội dung riêng tư chỉ cho học viên",
        video_url="https://example.com/secret-video",
    )

    list_res = client.get("/api/courses")
    assert list_res.status_code == 200
    list_text = list_res.get_data(as_text=True)
    assert "Nội dung riêng tư chỉ cho học viên" not in list_text
    assert "https://example.com/secret-video" not in list_text

    detail_res = client.get(f"/api/courses/{course.id}")
    assert detail_res.status_code == 200
    detail_payload = detail_res.get_json()
    assert detail_payload is not None
    assert len(detail_payload["course"]["lessons"]) == 1
    lesson_meta = detail_payload["course"]["lessons"][0]
    assert "content" not in lesson_meta
    assert "video_url" not in lesson_meta
