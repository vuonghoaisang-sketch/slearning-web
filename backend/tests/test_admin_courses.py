"""Kiểm thử API ADMIN tạo khóa học (POST /api/admin/courses)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import bcrypt
import jwt
import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import func, select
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


def test_admin_create_course_success(app: Flask, client: FlaskClient) -> None:
    """ADMIN tạo khóa học hợp lệ nhận HTTP 201 và status mặc định là DRAFT."""
    admin = _seed_user(app, username="admin_c1", email="adminc1@example.com", role=UserRole.ADMIN)

    response = client.post(
        "/api/admin/courses",
        json={
            "title": "Lập trình Python cơ bản",
            "description": "Khóa học dành cho người mới bắt đầu.",
            "thumbnail": "https://example.com/python.jpg",
            "price": 199000,
        },
        headers=_auth_header(app, admin),
    )

    assert response.status_code == 201
    payload = response.get_json()
    assert payload is not None
    course = payload["course"]
    assert course["title"] == "Lập trình Python cơ bản"
    assert course["description"] == "Khóa học dành cho người mới bắt đầu."
    assert course["thumbnail"] == "https://example.com/python.jpg"
    assert course["price"] == 199000.0
    assert course["status"] == CourseStatus.DRAFT
    assert "created_at" in course
    assert "id" in course

    # Khóa học mới tạo ở trạng thái DRAFT không xuất hiện trên API công khai.
    public_list = client.get("/api/courses").get_json()
    assert public_list is not None
    assert public_list["courses"] == []
    assert client.get(f"/api/courses/{course['id']}").status_code == 404


def test_admin_create_course_requires_valid_token(client: FlaskClient) -> None:
    """Không gửi token hoặc token sai đều phải trả HTTP 401."""
    body = {"title": "Khóa học mới"}
    assert client.post("/api/admin/courses", json=body).status_code == 401
    assert (
        client.post(
            "/api/admin/courses",
            json=body,
            headers={"Authorization": "Bearer invalid.jwt.token"},
        ).status_code
        == 401
    )


def test_user_cannot_create_course_returns_403(app: Flask, client: FlaskClient) -> None:
    """Tài khoản USER không được phép tạo khóa học (HTTP 403)."""
    user = _seed_user(app, username="user_c1", email="userc1@example.com", role=UserRole.USER)

    response = client.post(
        "/api/admin/courses",
        json={"title": "Khóa học trái phép"},
        headers=_auth_header(app, user),
    )
    assert response.status_code == 403


@pytest.mark.parametrize(
    "title",
    [
        None,
        "",
        "   ",
        "A" * 201,
    ],
)
def test_admin_create_course_invalid_title_returns_400(
    app: Flask,
    client: FlaskClient,
    title: str | None,
) -> None:
    """Thiếu title, title rỗng/chỉ khoảng trắng hoặc vượt 200 ký tự phải trả HTTP 400."""
    admin = _seed_user(app, username="admin_c2", email="adminc2@example.com", role=UserRole.ADMIN)
    body: dict[str, object] = {} if title is None else {"title": title}

    response = client.post("/api/admin/courses", json=body, headers=_auth_header(app, admin))
    assert response.status_code == 400


@pytest.mark.parametrize(
    "price",
    [
        -1,
        -0.5,
        "abc",
        True,
        "NaN",
        "Infinity",
    ],
)
def test_admin_create_course_invalid_price_returns_400(
    app: Flask,
    client: FlaskClient,
    price: object,
) -> None:
    """Giá âm, boolean hoặc không phải số hữu hạn hợp lệ phải trả HTTP 400."""
    admin = _seed_user(app, username="admin_c3", email="adminc3@example.com", role=UserRole.ADMIN)

    response = client.post(
        "/api/admin/courses",
        json={"title": "Khóa học hợp lệ", "price": price},
        headers=_auth_header(app, admin),
    )
    assert response.status_code == 400


def test_admin_create_course_thumbnail_too_long_returns_400(
    app: Flask,
    client: FlaskClient,
) -> None:
    """thumbnail vượt 500 ký tự phải trả HTTP 400."""
    admin = _seed_user(app, username="admin_c4", email="adminc4@example.com", role=UserRole.ADMIN)
    long_url = "https://example.com/" + "a" * 500

    response = client.post(
        "/api/admin/courses",
        json={"title": "Khóa học hợp lệ", "thumbnail": long_url},
        headers=_auth_header(app, admin),
    )
    assert response.status_code == 400


@pytest.mark.parametrize("attempted_status", [CourseStatus.PUBLISHED, CourseStatus.ARCHIVED])
def test_admin_create_course_ignores_client_status_id_and_created_at(
    app: Flask,
    client: FlaskClient,
    attempted_status: str,
) -> None:
    """Client gửi status PUBLISHED/ARCHIVED, id hay created_at vẫn luôn tạo DRAFT."""
    admin = _seed_user(app, username="admin_c5", email="adminc5@example.com", role=UserRole.ADMIN)

    response = client.post(
        "/api/admin/courses",
        json={
            "id": 99999,
            "created_at": "2000-01-01T00:00:00+00:00",
            "title": f"Thử tự xuất bản {attempted_status}",
            "status": attempted_status,
        },
        headers=_auth_header(app, admin),
    )

    assert response.status_code == 201
    payload = response.get_json()
    assert payload is not None
    course = payload["course"]
    assert course["id"] != 99999
    assert course["status"] == CourseStatus.DRAFT
    assert course["description"] == ""
    assert course["thumbnail"] is None
    assert course["price"] == 0.0
    assert not str(course["created_at"]).startswith("2000-01-01")

    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        saved = session.scalar(select(Course).where(Course.id == course["id"]))
        assert saved is not None
        assert saved.status == CourseStatus.DRAFT


def test_public_course_list_and_detail_still_work_with_published_course(
    app: Flask,
    client: FlaskClient,
) -> None:
    """API danh sách và chi tiết khóa học cũ vẫn hoạt động bình thường với khóa PUBLISHED."""
    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        course = Course(
            title="SQL thực chiến",
            description="Khóa học công khai",
            price=Decimal("0.00"),
            status=CourseStatus.PUBLISHED,
        )
        session.add(course)
        session.commit()
        session.refresh(course)
        course_id = course.id

    list_res = client.get("/api/courses")
    assert list_res.status_code == 200
    list_payload = list_res.get_json()
    assert list_payload is not None
    assert [c["id"] for c in list_payload["courses"]] == [course_id]

    detail_res = client.get(f"/api/courses/{course_id}")
    assert detail_res.status_code == 200
    detail_payload = detail_res.get_json()
    assert detail_payload is not None
    assert detail_payload["course"]["id"] == course_id
    assert "status" not in detail_payload["course"]


def _seed_course(
    app: Flask,
    *,
    title: str = "Khóa học ban đầu",
    description: str = "Mô tả ban đầu",
    thumbnail: str | None = "https://example.com/old.jpg",
    price: Decimal = Decimal("100000.00"),
    status: str = CourseStatus.DRAFT,
) -> Course:
    """Tạo nhanh một khóa học mẫu để kiểm thử cập nhật."""
    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        course = Course(
            title=title,
            description=description,
            thumbnail=thumbnail,
            price=price,
            status=status,
        )
        session.add(course)
        session.commit()
        session.refresh(course)
        return course


def test_admin_update_course_success(app: Flask, client: FlaskClient) -> None:
    """ADMIN cập nhật đầy đủ các trường hợp lệ nhận HTTP 200 và lưu đúng vào DB."""
    admin = _seed_user(app, username="admin_u1", email="adminu1@example.com", role=UserRole.ADMIN)
    course = _seed_course(app)

    response = client.put(
        f"/api/admin/courses/{course.id}",
        json={
            "title": "Python nâng cao",
            "description": "Mô tả mới",
            "thumbnail": "https://example.com/new.jpg",
            "price": 250000,
            "status": CourseStatus.PUBLISHED,
        },
        headers=_auth_header(app, admin),
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload is not None
    updated = payload["course"]
    assert updated["id"] == course.id
    assert updated["title"] == "Python nâng cao"
    assert updated["description"] == "Mô tả mới"
    assert updated["thumbnail"] == "https://example.com/new.jpg"
    assert updated["price"] == 250000.0
    assert updated["status"] == CourseStatus.PUBLISHED


def test_admin_update_course_requires_valid_token(app: Flask, client: FlaskClient) -> None:
    """Không gửi token hoặc token sai đều phải trả HTTP 401."""
    course = _seed_course(app)
    body = {"title": "Tên mới"}

    assert client.put(f"/api/admin/courses/{course.id}", json=body).status_code == 401
    assert (
        client.put(
            f"/api/admin/courses/{course.id}",
            json=body,
            headers={"Authorization": "Bearer invalid.jwt.token"},
        ).status_code
        == 401
    )


def test_user_cannot_update_course_returns_403(app: Flask, client: FlaskClient) -> None:
    """Tài khoản USER gọi API cập nhật khóa học phải nhận HTTP 403."""
    user = _seed_user(app, username="user_u1", email="useru1@example.com", role=UserRole.USER)
    course = _seed_course(app)

    response = client.put(
        f"/api/admin/courses/{course.id}",
        json={"title": "Cố sửa"},
        headers=_auth_header(app, user),
    )
    assert response.status_code == 403


def test_admin_update_nonexistent_course_returns_404(app: Flask, client: FlaskClient) -> None:
    """Cập nhật khóa học không tồn tại phải trả HTTP 404."""
    admin = _seed_user(app, username="admin_u2", email="adminu2@example.com", role=UserRole.ADMIN)

    response = client.put(
        "/api/admin/courses/99999",
        json={"title": "Tên mới"},
        headers=_auth_header(app, admin),
    )
    assert response.status_code == 404


def test_admin_update_course_partial_fields_and_empty_body(
    app: Flask,
    client: FlaskClient,
) -> None:
    """Cập nhật từng trường riêng lẻ giữ nguyên các trường còn lại; body rỗng không đổi dữ liệu."""
    admin = _seed_user(app, username="admin_u3", email="adminu3@example.com", role=UserRole.ADMIN)
    course = _seed_course(app)
    headers = _auth_header(app, admin)

    # Gửi body rỗng: không làm thay đổi dữ liệu.
    empty_res = client.put(f"/api/admin/courses/{course.id}", json={}, headers=headers)
    assert empty_res.status_code == 200
    empty_payload = empty_res.get_json()
    assert empty_payload is not None
    assert empty_payload["course"]["title"] == "Khóa học ban đầu"
    assert empty_payload["course"]["price"] == 100000.0

    # Chỉ cập nhật title.
    res_title = client.put(
        f"/api/admin/courses/{course.id}",
        json={"title": "Chỉ đổi tên"},
        headers=headers,
    )
    assert res_title.status_code == 200
    p_title = res_title.get_json()
    assert p_title is not None
    assert p_title["course"]["title"] == "Chỉ đổi tên"
    assert p_title["course"]["description"] == "Mô tả ban đầu"
    assert p_title["course"]["price"] == 100000.0

    # Chỉ đặt thumbnail về null.
    res_thumb = client.put(
        f"/api/admin/courses/{course.id}",
        json={"thumbnail": None},
        headers=headers,
    )
    assert res_thumb.status_code == 200
    p_thumb = res_thumb.get_json()
    assert p_thumb is not None
    assert p_thumb["course"]["thumbnail"] is None
    assert p_thumb["course"]["title"] == "Chỉ đổi tên"


@pytest.mark.parametrize("title", [None, "", "   ", "A" * 201])
def test_admin_update_course_invalid_title_returns_400(
    app: Flask,
    client: FlaskClient,
    title: str | None,
) -> None:
    """title rỗng, null hoặc vượt 200 ký tự phải trả HTTP 400."""
    admin = _seed_user(app, username="admin_u4", email="adminu4@example.com", role=UserRole.ADMIN)
    course = _seed_course(app)

    response = client.put(
        f"/api/admin/courses/{course.id}",
        json={"title": title},
        headers=_auth_header(app, admin),
    )
    assert response.status_code == 400


def test_admin_update_course_thumbnail_too_long_returns_400(
    app: Flask,
    client: FlaskClient,
) -> None:
    """thumbnail vượt 500 ký tự phải trả HTTP 400."""
    admin = _seed_user(app, username="admin_u5", email="adminu5@example.com", role=UserRole.ADMIN)
    course = _seed_course(app)

    response = client.put(
        f"/api/admin/courses/{course.id}",
        json={"thumbnail": "https://example.com/" + "a" * 500},
        headers=_auth_header(app, admin),
    )
    assert response.status_code == 400


@pytest.mark.parametrize(
    "price",
    [
        None,
        "",
        -1,
        -0.5,
        "abc",
        True,
        "NaN",
        "Infinity",
        "10000000000.00",
    ],
)
def test_admin_update_course_invalid_price_returns_400(
    app: Flask,
    client: FlaskClient,
    price: object,
) -> None:
    """price null, rỗng, âm, bool, NaN, Infinity hoặc vượt Numeric(12,2) phải trả HTTP 400."""
    admin = _seed_user(app, username="admin_u6", email="adminu6@example.com", role=UserRole.ADMIN)
    course = _seed_course(app)

    response = client.put(
        f"/api/admin/courses/{course.id}",
        json={"price": price},
        headers=_auth_header(app, admin),
    )
    assert response.status_code == 400


@pytest.mark.parametrize("bad_status", ["PUBLIC", "DELETED", "", None, 123])
def test_admin_update_course_invalid_status_returns_400(
    app: Flask,
    client: FlaskClient,
    bad_status: object,
) -> None:
    """status ngoài DRAFT / PUBLISHED / ARCHIVED phải trả HTTP 400."""
    admin = _seed_user(app, username="admin_u7", email="adminu7@example.com", role=UserRole.ADMIN)
    course = _seed_course(app)

    response = client.put(
        f"/api/admin/courses/{course.id}",
        json={"status": bad_status},
        headers=_auth_header(app, admin),
    )
    assert response.status_code == 400


def test_admin_update_course_ignores_id_and_created_at(app: Flask, client: FlaskClient) -> None:
    """Không cho phép thay đổi id, created_at hoặc các trường ngoài danh sách cho phép."""
    admin = _seed_user(app, username="admin_u8", email="adminu8@example.com", role=UserRole.ADMIN)
    course = _seed_course(app)
    original_created_at = course.created_at.isoformat()

    response = client.put(
        f"/api/admin/courses/{course.id}",
        json={
            "id": 99999,
            "created_at": "2000-01-01T00:00:00+00:00",
            "title": "Đã sửa tên",
            "unknown_field": "ignored",
        },
        headers=_auth_header(app, admin),
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload is not None
    updated = payload["course"]
    assert updated["id"] == course.id
    assert updated["title"] == "Đã sửa tên"
    assert updated["created_at"] == original_created_at


def test_admin_update_course_publish_and_archive_visibility(
    app: Flask,
    client: FlaskClient,
) -> None:
    """Chuyển status sang PUBLISHED thì hiện trên API công khai; ARCHIVED thì ẩn lại."""
    admin = _seed_user(app, username="admin_u9", email="adminu9@example.com", role=UserRole.ADMIN)
    course = _seed_course(app, status=CourseStatus.DRAFT)
    headers = _auth_header(app, admin)

    assert client.get(f"/api/courses/{course.id}").status_code == 404

    pub_res = client.put(
        f"/api/admin/courses/{course.id}",
        json={"status": CourseStatus.PUBLISHED},
        headers=headers,
    )
    assert pub_res.status_code == 200
    assert client.get(f"/api/courses/{course.id}").status_code == 200

    arch_res = client.put(
        f"/api/admin/courses/{course.id}",
        json={"status": CourseStatus.ARCHIVED},
        headers=headers,
    )
    assert arch_res.status_code == 200
    assert client.get(f"/api/courses/{course.id}").status_code == 404


def test_admin_archive_course_requires_valid_token(app: Flask, client: FlaskClient) -> None:
    """Không gửi token hoặc token không hợp lệ đều phải trả HTTP 401."""
    course = _seed_course(app, status=CourseStatus.PUBLISHED)

    assert client.delete(f"/api/admin/courses/{course.id}").status_code == 401
    assert (
        client.delete(
            f"/api/admin/courses/{course.id}",
            headers={"Authorization": "Bearer invalid.jwt.token"},
        ).status_code
        == 401
    )


def test_user_cannot_archive_course_returns_403(app: Flask, client: FlaskClient) -> None:
    """Tài khoản USER gọi API ẩn khóa học phải nhận HTTP 403."""
    user = _seed_user(app, username="user_a1", email="usera1@example.com", role=UserRole.USER)
    course = _seed_course(app, status=CourseStatus.PUBLISHED)

    response = client.delete(
        f"/api/admin/courses/{course.id}",
        headers=_auth_header(app, user),
    )
    assert response.status_code == 403


def test_admin_archive_nonexistent_course_returns_404(app: Flask, client: FlaskClient) -> None:
    """Ẩn khóa học không tồn tại phải trả HTTP 404."""
    admin = _seed_user(app, username="admin_a1", email="admina1@example.com", role=UserRole.ADMIN)

    response = client.delete("/api/admin/courses/99999", headers=_auth_header(app, admin))
    assert response.status_code == 404


def test_admin_archive_course_soft_deletes_and_preserves_related_data(
    app: Flask,
    client: FlaskClient,
) -> None:
    """Archive chuyển sang ARCHIVED, ẩn khỏi API công khai, gọi lại an toàn và giữ dữ liệu cũ."""
    admin = _seed_user(app, username="admin_a2", email="admina2@example.com", role=UserRole.ADMIN)
    student = _seed_user(app, username="student_a2", email="stua2@example.com", role=UserRole.USER)
    course = _seed_course(app, title="Khóa học sẽ ẩn", status=CourseStatus.PUBLISHED)

    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        lesson = Lesson(
            course_id=course.id,
            title="Bài học 1",
            content="Nội dung cần giữ nguyên",
            position=1,
        )
        session.add(lesson)
        session.flush()
        session.add(Enrollment(user_id=student.id, course_id=course.id))
        session.add(
            LessonProgress(
                user_id=student.id,
                lesson_id=lesson.id,
                is_completed=True,
                completed_at=datetime.now(UTC),
            )
        )
        session.commit()
        lesson_id = lesson.id

    headers = _auth_header(app, admin)
    first_res = client.delete(f"/api/admin/courses/{course.id}", headers=headers)
    assert first_res.status_code == 200
    first_payload = first_res.get_json()
    assert first_payload is not None
    assert first_payload["message"] == "Đã ẩn khóa học thành công."
    assert first_payload["course"]["status"] == CourseStatus.ARCHIVED

    # Không còn xuất hiện trên API danh sách và chi tiết công khai.
    public_list = client.get("/api/courses").get_json()
    assert public_list is not None
    assert public_list["courses"] == []
    assert client.get(f"/api/courses/{course.id}").status_code == 404

    # Gọi archive lần thứ hai vẫn an toàn và trả HTTP 200.
    second_res = client.delete(f"/api/admin/courses/{course.id}", headers=headers)
    assert second_res.status_code == 200
    second_payload = second_res.get_json()
    assert second_payload is not None
    assert second_payload["message"] == "Khóa học đã được ẩn trước đó."
    assert second_payload["course"]["status"] == CourseStatus.ARCHIVED

    # Bản ghi khóa học cùng toàn bộ lessons, enrollments, lesson_progress vẫn còn nguyên.
    with session_factory() as session:
        saved_course = session.scalar(select(Course).where(Course.id == course.id))
        assert saved_course is not None
        assert saved_course.status == CourseStatus.ARCHIVED

        lesson_count = session.scalar(
            select(func.count(Lesson.id)).where(Lesson.course_id == course.id)
        )
        enrollment_count = session.scalar(
            select(func.count(Enrollment.id)).where(Enrollment.course_id == course.id)
        )
        progress_count = session.scalar(
            select(func.count(LessonProgress.id)).where(LessonProgress.lesson_id == lesson_id)
        )
        assert lesson_count == 1
        assert enrollment_count == 1
        assert progress_count == 1


def test_admin_list_courses_requires_valid_token(client: FlaskClient) -> None:
    """Không gửi token hoặc token sai đều phải trả HTTP 401 khi gọi GET /api/admin/courses."""
    assert client.get("/api/admin/courses").status_code == 401
    assert (
        client.get(
            "/api/admin/courses",
            headers={"Authorization": "Bearer invalid.jwt.token"},
        ).status_code
        == 401
    )


def test_user_cannot_list_admin_courses_returns_403(app: Flask, client: FlaskClient) -> None:
    """Tài khoản USER không được phép truy cập danh sách khóa học quản trị."""
    user = _seed_user(app, username="user_l1", email="userl1@example.com", role=UserRole.USER)
    _seed_course(app, title="Khóa học ẩn", status=CourseStatus.DRAFT)

    response = client.get("/api/admin/courses", headers=_auth_header(app, user))
    assert response.status_code == 403


def test_admin_list_courses_returns_all_statuses_and_empty_state(
    app: Flask,
    client: FlaskClient,
) -> None:
    """ADMIN xem được danh sách rỗng và thấy đủ khóa học DRAFT, PUBLISHED, ARCHIVED."""
    admin = _seed_user(app, username="admin_l1", email="adminl1@example.com", role=UserRole.ADMIN)
    headers = _auth_header(app, admin)

    empty_res = client.get("/api/admin/courses", headers=headers)
    assert empty_res.status_code == 200
    assert empty_res.get_json() == {
        "courses": [],
        "pagination": {"page": 1, "per_page": 10, "total": 0, "pages": 0},
    }

    c_draft = _seed_course(app, title="Khóa Nháp", status=CourseStatus.DRAFT)
    c_pub = _seed_course(app, title="Khóa Xuất Bản", status=CourseStatus.PUBLISHED)
    c_arch = _seed_course(app, title="Khóa Lưu Trữ", status=CourseStatus.ARCHIVED)

    list_res = client.get("/api/admin/courses", headers=headers)
    assert list_res.status_code == 200
    payload = list_res.get_json()
    assert payload is not None
    assert payload["pagination"] == {"page": 1, "per_page": 10, "total": 3, "pages": 1}

    returned_ids = {item["id"] for item in payload["courses"]}
    returned_statuses = {item["status"] for item in payload["courses"]}
    assert returned_ids == {c_draft.id, c_pub.id, c_arch.id}
    assert returned_statuses == {
        CourseStatus.DRAFT,
        CourseStatus.PUBLISHED,
        CourseStatus.ARCHIVED,
    }
    for item in payload["courses"]:
        assert set(item.keys()) == {
            "id",
            "title",
            "description",
            "thumbnail",
            "image_url",
            "topic",
            "lesson_count",
            "price",
            "status",
            "created_at",
        }


def test_admin_list_courses_pagination_and_ordering(app: Flask, client: FlaskClient) -> None:
    """Phân trang đúng và sắp xếp ổn định ưu tiên khóa học mới tạo trước (id giảm dần)."""
    admin = _seed_user(app, username="admin_l2", email="adminl2@example.com", role=UserRole.ADMIN)
    headers = _auth_header(app, admin)

    created = [
        _seed_course(app, title=f"Khóa {i}", status=CourseStatus.DRAFT)
        for i in range(1, 4)
    ]

    page1 = client.get("/api/admin/courses?page=1&per_page=2", headers=headers)
    assert page1.status_code == 200
    p1 = page1.get_json()
    assert p1 is not None
    assert p1["pagination"] == {"page": 1, "per_page": 2, "total": 3, "pages": 2}
    assert [c["id"] for c in p1["courses"]] == [created[2].id, created[1].id]

    page2 = client.get("/api/admin/courses?page=2&per_page=2", headers=headers)
    assert page2.status_code == 200
    p2 = page2.get_json()
    assert p2 is not None
    assert p2["pagination"] == {"page": 2, "per_page": 2, "total": 3, "pages": 2}
    assert [c["id"] for c in p2["courses"]] == [created[0].id]


@pytest.mark.parametrize(
    "query",
    [
        "page=0",
        "page=-1",
        "page=abc",
        "per_page=0",
        "per_page=51",
        "per_page=xyz",
    ],
)
def test_admin_list_courses_invalid_pagination_returns_400(
    app: Flask,
    client: FlaskClient,
    query: str,
) -> None:
    """Tham số phân trang không hợp lệ phải trả HTTP 400."""
    admin = _seed_user(app, username="admin_l3", email="adminl3@example.com", role=UserRole.ADMIN)
    response = client.get(f"/api/admin/courses?{query}", headers=_auth_header(app, admin))
    assert response.status_code == 400
