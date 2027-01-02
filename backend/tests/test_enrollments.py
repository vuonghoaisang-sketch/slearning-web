"""Kiểm thử API đăng ký khóa học (POST /api/courses/<id>/enroll) và GET /api/my-courses."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import bcrypt
import jwt
from flask import Flask
from flask.testing import FlaskClient
from pytest import MonkeyPatch
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.models.course import Course, CourseStatus
from app.models.enrollment import Enrollment
from app.models.lesson import Lesson
from app.models.lesson_progress import LessonProgress
from app.models.user import User, UserRole


def _seed_user(
    app: Flask,
    *,
    username: str,
    email: str,
    role: str = UserRole.USER,
) -> User:
    """Tạo nhanh tài khoản test trong SQLite."""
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


def _seed_course(
    app: Flask,
    *,
    title: str,
    description: str = "Mô tả khóa học",
    price: Decimal = Decimal("99000.00"),
    status: str = CourseStatus.PUBLISHED,
) -> Course:
    """Tạo nhanh khóa học test trong SQLite."""
    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        course = Course(title=title, description=description, price=price, status=status)
        session.add(course)
        session.commit()
        session.refresh(course)
        return course


def _auth_header(app: Flask, user: User) -> dict[str, str]:
    """Tạo header Authorization Bearer JWT hợp lệ cho user."""
    now = datetime.now(UTC)
    token = jwt.encode(
        {"sub": str(user.id), "username": user.username, "role": user.role,
         "iat": now, "exp": now + timedelta(hours=1)},
        str(app.config["JWT_SECRET_KEY"]),
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def test_enroll_and_my_courses_require_valid_token(app: Flask, client: FlaskClient) -> None:
    """Không có token hoặc token sai đều phải nhận HTTP 401."""
    course = _seed_course(app, title="Python cơ bản")

    assert client.post(f"/api/courses/{course.id}/enroll").status_code == 401
    assert client.get("/api/my-courses").status_code == 401

    bad_header = {"Authorization": "Bearer invalid.jwt.token"}
    assert client.post(f"/api/courses/{course.id}/enroll", headers=bad_header).status_code == 401
    assert client.get("/api/my-courses", headers=bad_header).status_code == 401


def test_user_can_enroll_published_course(app: Flask, client: FlaskClient) -> None:
    """USER đăng ký khóa học PUBLISHED thành công và nhận HTTP 201."""
    user = _seed_user(app, username="hocvien01", email="hv01@example.com")
    course = _seed_course(app, title="Flask API", price=Decimal("150000.00"))

    response = client.post(
        f"/api/courses/{course.id}/enroll",
        headers=_auth_header(app, user),
    )

    assert response.status_code == 201
    payload = response.get_json()
    assert payload is not None
    assert payload["enrollment"]["course_id"] == course.id
    assert "id" in payload["enrollment"]
    assert "enrolled_at" in payload["enrollment"]
    assert "user_id" not in payload["enrollment"]


def test_admin_cannot_enroll_or_list_my_courses(app: Flask, client: FlaskClient) -> None:
    """Tài khoản ADMIN bị từ chối (HTTP 403) ở cả hai endpoint đăng ký và khóa học của tôi."""
    admin = _seed_user(app, username="admin01", email="admin01@example.com", role=UserRole.ADMIN)
    course = _seed_course(app, title="SQL cơ bản")
    headers = _auth_header(app, admin)

    assert client.post(f"/api/courses/{course.id}/enroll", headers=headers).status_code == 403
    assert client.get("/api/my-courses", headers=headers).status_code == 403


def test_enroll_nonexistent_or_unpublished_course_returns_404(
    app: Flask,
    client: FlaskClient,
) -> None:
    """Khóa học không tồn tại, DRAFT hoặc ARCHIVED đều trả HTTP 404."""
    user = _seed_user(app, username="hocvien02", email="hv02@example.com")
    draft = _seed_course(app, title="Bản nháp", status=CourseStatus.DRAFT)
    archived = _seed_course(app, title="Đã ẩn", status=CourseStatus.ARCHIVED)
    headers = _auth_header(app, user)

    assert client.post("/api/courses/99999/enroll", headers=headers).status_code == 404
    assert client.post(f"/api/courses/{draft.id}/enroll", headers=headers).status_code == 404
    assert client.post(f"/api/courses/{archived.id}/enroll", headers=headers).status_code == 404


def test_enroll_duplicate_returns_409(app: Flask, client: FlaskClient) -> None:
    """Đăng ký trùng cùng một khóa học phải trả HTTP 409 và không tạo bản ghi thứ hai."""
    user = _seed_user(app, username="hocvien03", email="hv03@example.com")
    course = _seed_course(app, title="Docker cơ bản")
    headers = _auth_header(app, user)

    first = client.post(f"/api/courses/{course.id}/enroll", headers=headers)
    second = client.post(f"/api/courses/{course.id}/enroll", headers=headers)

    assert first.status_code == 201
    assert second.status_code == 409

    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        count = session.scalar(
            select(func.count(Enrollment.id)).where(
                Enrollment.user_id == user.id,
                Enrollment.course_id == course.id,
            )
        )
        assert count == 1


def test_enroll_handles_concurrent_integrity_error_as_409(
    app: Flask,
    client: FlaskClient,
    monkeypatch: MonkeyPatch,
) -> None:
    """Mô phỏng hai request vượt qua bước kiểm tra cùng lúc và đụng unique constraint."""
    user = _seed_user(app, username="hocvien04", email="hv04@example.com")
    course = _seed_course(app, title="Git cơ bản")
    headers = _auth_header(app, user)

    def fake_commit(self: Session) -> None:
        raise IntegrityError("INSERT INTO enrollments ...", {}, Exception("UNIQUE constraint"))

    monkeypatch.setattr(Session, "commit", fake_commit)

    response = client.post(f"/api/courses/{course.id}/enroll", headers=headers)
    assert response.status_code == 409


def test_my_courses_isolation_and_ignores_spoofed_user_id(
    app: Flask,
    client: FlaskClient,
) -> None:
    """USER A không thấy khóa học của USER B; bỏ qua mọi user_id giả mạo từ client."""
    user_a = _seed_user(app, username="user_a", email="a@example.com")
    user_b = _seed_user(app, username="user_b", email="b@example.com")
    course_1 = _seed_course(app, title="Khóa 1", price=Decimal("100000.00"))
    course_2 = _seed_course(app, title="Khóa 2", price=Decimal("200000.00"))

    headers_a = _auth_header(app, user_a)
    headers_b = _auth_header(app, user_b)

    # User A cố gửi user_id của User B trong body nhưng bản ghi vẫn thuộc User A.
    enroll_res = client.post(
        f"/api/courses/{course_1.id}/enroll",
        json={"user_id": user_b.id},
        headers=headers_a,
    )
    assert enroll_res.status_code == 201
    assert client.post(f"/api/courses/{course_2.id}/enroll", headers=headers_b).status_code == 201

    res_a = client.get(
        f"/api/my-courses?user_id={user_b.id}",
        headers={**headers_a, "X-User-Id": str(user_b.id)},
    )
    assert res_a.status_code == 200
    payload_a = res_a.get_json()
    assert payload_a is not None
    assert len(payload_a["courses"]) == 1

    item = payload_a["courses"][0]
    assert item["id"] == course_1.id
    assert item["title"] == "Khóa 1"
    assert item["description"] == "Mô tả khóa học"
    assert item["thumbnail"] is None
    assert item["price"] == 100000.0
    assert "id" in item["enrollment"]
    assert "enrolled_at" in item["enrollment"]
    assert "password_hash" not in item
    assert "status" not in item
    assert "user_id" not in item


def test_my_courses_empty_for_user_without_enrollment(app: Flask, client: FlaskClient) -> None:
    """USER chưa đăng ký khóa học nào nhận về danh sách rỗng."""
    user = _seed_user(app, username="hocvien_moi", email="moi@example.com")

    response = client.get("/api/my-courses", headers=_auth_header(app, user))

    assert response.status_code == 200
    assert response.get_json() == {"courses": []}


def test_my_courses_returns_real_lesson_progress(app: Flask, client: FlaskClient) -> None:
    """GET /api/my-courses trả đúng total_lessons, completed_lessons và progress_percent."""
    user = _seed_user(app, username="hocvien_progress", email="progress@example.com")
    course_empty = _seed_course(app, title="Khóa chưa có bài")
    course_with_lessons = _seed_course(app, title="Khóa có bài học")

    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        lesson_1 = Lesson(course_id=course_with_lessons.id, title="Bài 1", position=1)
        lesson_2 = Lesson(course_id=course_with_lessons.id, title="Bài 2", position=2)
        lesson_3 = Lesson(course_id=course_with_lessons.id, title="Bài 3", position=3)
        lesson_4 = Lesson(course_id=course_with_lessons.id, title="Bài 4", position=4)
        session.add_all([lesson_1, lesson_2, lesson_3, lesson_4])
        session.flush()

        # Chỉ đánh dấu hoàn thành 1/4 bài (is_completed=True) và 1 bài chưa xong (False).
        session.add_all(
            [
                LessonProgress(user_id=user.id, lesson_id=lesson_1.id, is_completed=True),
                LessonProgress(user_id=user.id, lesson_id=lesson_2.id, is_completed=False),
            ]
        )
        session.commit()

    headers = _auth_header(app, user)
    assert client.post(f"/api/courses/{course_empty.id}/enroll", headers=headers).status_code == 201
    assert (
        client.post(f"/api/courses/{course_with_lessons.id}/enroll", headers=headers).status_code
        == 201
    )

    response = client.get("/api/my-courses", headers=headers)
    assert response.status_code == 200
    items = {item["id"]: item for item in response.get_json()["courses"]}

    assert items[course_empty.id]["total_lessons"] == 0
    assert items[course_empty.id]["completed_lessons"] == 0
    assert items[course_empty.id]["progress_percent"] == 0

    assert items[course_with_lessons.id]["total_lessons"] == 4
    assert items[course_with_lessons.id]["completed_lessons"] == 1
    assert items[course_with_lessons.id]["progress_percent"] == 25
