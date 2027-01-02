"""Kiểm thử hai API công khai: GET /api/courses và GET /api/courses/<id>."""

from __future__ import annotations

from decimal import Decimal

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy.orm import Session, sessionmaker

from app.models.course import Course, CourseStatus
from app.models.lesson import Lesson


def _seed_course(
    app: Flask,
    *,
    title: str,
    description: str = "Mô tả khóa học",
    thumbnail: str | None = None,
    topic: str | None = None,
    price: Decimal = Decimal("0.00"),
    status: str = CourseStatus.PUBLISHED,
) -> Course:
    """Tạo nhanh một khóa học mẫu trực tiếp trong SQLite test."""
    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        course = Course(
            title=title,
            description=description,
            thumbnail=thumbnail,
            topic=topic,
            price=price,
            status=status,
        )
        session.add(course)
        session.commit()
        session.refresh(course)
        return course


def _seed_lesson(
    app: Flask,
    *,
    course_id: int,
    title: str,
    position: int,
    content: str = "Nội dung bài học riêng tư",
    video_url: str | None = "https://example.com/private-video.mp4",
) -> Lesson:
    """Tạo nhanh một bài học mẫu trực tiếp trong SQLite test."""
    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        lesson = Lesson(
            course_id=course_id,
            title=title,
            position=position,
            content=content,
            video_url=video_url,
        )
        session.add(lesson)
        session.commit()
        session.refresh(lesson)
        return lesson


def test_list_courses_empty(client: FlaskClient) -> None:
    """Khi chưa có khóa học công khai nào, trả danh sách rỗng và pagination hợp lệ."""
    response = client.get("/api/courses")

    assert response.status_code == 200
    assert response.get_json() == {
        "courses": [],
        "pagination": {
            "page": 1,
            "per_page": 10,
            "total": 0,
            "pages": 0,
        },
    }


def test_list_courses_returns_only_published_without_internal_fields(
    app: Flask,
    client: FlaskClient,
) -> None:
    """Chỉ trả khóa học PUBLISHED và không làm lộ trường nội bộ như status, created_at."""
    published = _seed_course(
        app,
        title="Python cơ bản",
        description="Học Python từ đầu",
        thumbnail="https://example.com/python.png",
        price=Decimal("199000.00"),
        status=CourseStatus.PUBLISHED,
    )
    _seed_course(app, title="Khóa học nháp", status=CourseStatus.DRAFT)
    _seed_course(app, title="Khóa học đã ẩn", status=CourseStatus.ARCHIVED)

    response = client.get("/api/courses")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload is not None
    assert payload["pagination"]["total"] == 1
    assert payload["pagination"]["pages"] == 1
    assert payload["courses"] == [
        {
            "id": published.id,
            "title": "Python cơ bản",
            "description": "Học Python từ đầu",
            "thumbnail": "https://example.com/python.png",
            "image_url": "https://example.com/python.png",
            "topic": None,
            "lesson_count": 0,
            "price": 199000.0,
        }
    ]
    assert "status" not in payload["courses"][0]
    assert "created_at" not in payload["courses"][0]


def test_list_courses_search_case_insensitive_and_escapes_wildcards(
    app: Flask,
    client: FlaskClient,
) -> None:
    """Tìm kiếm theo title không phân biệt hoa/thường và xử lý an toàn ký tự đặc biệt LIKE."""
    _seed_course(app, title="Flask REST API")
    _seed_course(app, title="Flutter cơ bản")
    _seed_course(app, title="Khóa 100% thực hành")

    res_flask = client.get("/api/courses?search=flask")
    assert res_flask.status_code == 200
    data_flask = res_flask.get_json()
    assert data_flask is not None
    assert [c["title"] for c in data_flask["courses"]] == ["Flask REST API"]

    res_percent = client.get("/api/courses?search=100%25")
    assert res_percent.status_code == 200
    data_percent = res_percent.get_json()
    assert data_percent is not None
    assert [c["title"] for c in data_percent["courses"]] == ["Khóa 100% thực hành"]


def test_list_courses_pagination(app: Flask, client: FlaskClient) -> None:
    """Phân trang trả đúng số phần tử mỗi trang, tổng số bản ghi và tổng số trang."""
    for idx in range(1, 6):
        _seed_course(app, title=f"Khóa học {idx}")

    res_page_1 = client.get("/api/courses?page=1&per_page=2")
    assert res_page_1.status_code == 200
    p1 = res_page_1.get_json()
    assert p1 is not None
    assert len(p1["courses"]) == 2
    assert p1["pagination"] == {"page": 1, "per_page": 2, "total": 5, "pages": 3}

    res_page_3 = client.get("/api/courses?page=3&per_page=2")
    assert res_page_3.status_code == 200
    p3 = res_page_3.get_json()
    assert p3 is not None
    assert len(p3["courses"]) == 1
    assert p3["pagination"] == {"page": 3, "per_page": 2, "total": 5, "pages": 3}


@pytest.mark.parametrize(
    "query_string",
    [
        "page=0",
        "page=-1",
        "page=abc",
        "per_page=0",
        "per_page=-2",
        "per_page=51",
        "per_page=xyz",
    ],
)
def test_list_courses_invalid_pagination_returns_400(
    client: FlaskClient,
    query_string: str,
) -> None:
    """Tham số page / per_page sai định dạng hoặc vượt giới hạn phải trả HTTP 400."""
    response = client.get(f"/api/courses?{query_string}")
    assert response.status_code == 400


def test_course_detail_returns_sorted_lesson_metadata_without_private_content(
    app: Flask,
    client: FlaskClient,
) -> None:
    """Chi tiết khóa học trả metadata bài học theo thứ tự position, không lộ content/video_url."""
    course = _seed_course(
        app,
        title="SQL cơ bản",
        description="Thực hành PostgreSQL",
        price=Decimal("0.00"),
    )
    # Cố tình thêm bài 2 trước bài 1 để kiểm tra API có sắp xếp đúng theo position.
    lesson_2 = _seed_lesson(app, course_id=course.id, title="Bài 2: JOIN", position=2)
    lesson_1 = _seed_lesson(app, course_id=course.id, title="Bài 1: SELECT", position=1)

    response = client.get(f"/api/courses/{course.id}")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload is not None
    assert payload["course"] == {
        "id": course.id,
        "title": "SQL cơ bản",
        "description": "Thực hành PostgreSQL",
        "thumbnail": None,
        "image_url": None,
        "topic": None,
        "lesson_count": 2,
        "price": 0.0,
        "lessons": [
            {"id": lesson_1.id, "title": "Bài 1: SELECT", "position": 1},
            {"id": lesson_2.id, "title": "Bài 2: JOIN", "position": 2},
        ],
    }
    for lesson in payload["course"]["lessons"]:
        assert "content" not in lesson
        assert "video_url" not in lesson
    assert "status" not in payload["course"]
    assert "created_at" not in payload["course"]


def test_course_detail_not_found_or_unpublished_returns_404(
    app: Flask,
    client: FlaskClient,
) -> None:
    """ID không tồn tại hoặc khóa học DRAFT / ARCHIVED đều trả HTTP 404."""
    draft = _seed_course(app, title="Nháp", status=CourseStatus.DRAFT)
    archived = _seed_course(app, title="Đã ẩn", status=CourseStatus.ARCHIVED)

    assert client.get("/api/courses/99999").status_code == 404
    assert client.get(f"/api/courses/{draft.id}").status_code == 404
    assert client.get(f"/api/courses/{archived.id}").status_code == 404


def test_list_course_topics_and_filter_by_topic_with_search_and_lesson_count(
    app: Flask,
    client: FlaskClient,
) -> None:
    """API /api/courses/topics trả đủ 6 chủ đề chuẩn; lọc theo topic + search + lesson_count thật."""
    c_fe = _seed_course(app, title="HTML và CSS cơ bản", topic="Frontend")
    c_be = _seed_course(app, title="Python Flask API", topic="Backend")
    _seed_course(app, title="Flutter Mobile", topic="Mobile")

    _seed_lesson(app, course_id=c_fe.id, title="Bài 1", position=1)
    _seed_lesson(app, course_id=c_fe.id, title="Bài 2", position=2)
    _seed_lesson(app, course_id=c_be.id, title="Bài 1", position=1)

    topics_res = client.get("/api/courses/topics")
    assert topics_res.status_code == 200
    assert topics_res.get_json() == {
        "topics": ["Frontend", "Backend", "Mobile", "Database", "Programming", "UI/UX"]
    }

    # Lọc theo chủ đề không phân biệt hoa/thường và trả đúng lesson_count thật
    fe_res = client.get("/api/courses?topic=frontend")
    assert fe_res.status_code == 200
    fe_courses = fe_res.get_json()["courses"]
    assert len(fe_courses) == 1
    assert fe_courses[0]["title"] == "HTML và CSS cơ bản"
    assert fe_courses[0]["topic"] == "Frontend"
    assert fe_courses[0]["lesson_count"] == 2

    # Kết hợp lọc chủ đề + tìm kiếm từ khóa
    combo_res = client.get("/api/courses?topic=Backend&search=flask")
    assert combo_res.status_code == 200
    combo_courses = combo_res.get_json()["courses"]
    assert len(combo_courses) == 1
    assert combo_courses[0]["title"] == "Python Flask API"
    assert combo_courses[0]["lesson_count"] == 1

    # Tìm kiếm không khớp chủ đề đang chọn -> rỗng
    miss_res = client.get("/api/courses?topic=Mobile&search=flask")
    assert miss_res.status_code == 200
    assert miss_res.get_json()["courses"] == []
