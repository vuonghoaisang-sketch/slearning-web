"""Kiểm thử cơ bản cho endpoint /api/health, xử lý lỗi và lược đồ model MVP."""

from __future__ import annotations

import pytest
from flask.testing import FlaskClient
from pytest import MonkeyPatch
from sqlalchemy import UniqueConstraint

from app.config import ProductionConfig
from app.models import Base


def test_health_check_returns_ok_with_connected_db(client: FlaskClient) -> None:
    """Endpoint GET /api/health phải trả về HTTP 200 và xác nhận DB đã kết nối."""
    response = client.get("/api/health")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload is not None
    assert payload["status"] == "ok"
    assert payload["service"] == "slearning-web-api"
    assert payload["environment"] == "testing"
    assert payload["version"] == "0.1.0"
    assert payload["database"] == "connected"
    assert "database_message" not in payload


def test_health_check_handles_disconnected_db(
    client: FlaskClient,
    monkeypatch: MonkeyPatch,
) -> None:
    """Khi DB mất kết nối, API vẫn phản hồi an toàn và không lộ chi tiết kết nối."""

    def fake_check(_app: object) -> tuple[bool, str]:
        return False, "disconnected"

    monkeypatch.setattr("app.routes.health.check_db_connection", fake_check)

    response = client.get("/api/health")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload is not None
    assert payload["status"] == "ok"
    assert payload["database"] == "disconnected"
    assert payload["database_message"] == "Không thể kết nối cơ sở dữ liệu."


def test_unknown_api_route_returns_json_404(client: FlaskClient) -> None:
    """Endpoint API không tồn tại phải trả về JSON 404 thay vì trang HTML."""
    response = client.get("/api/khong-ton-tai")

    assert response.status_code == 404
    payload = response.get_json()
    assert payload is not None
    assert payload["status_code"] == 404
    assert "error" in payload


def test_cors_header_added_for_allowed_origin(client: FlaskClient) -> None:
    """Origin nằm trong danh sách CORS_ORIGINS phải nhận được header cho phép."""
    response = client.get("/api/health", headers={"Origin": "http://localhost:5500"})

    assert response.status_code == 200
    assert response.headers.get("Access-Control-Allow-Origin") == "http://localhost:5500"


def test_mvp_models_and_constraints_registered() -> None:
    """Đảm bảo đủ 5 bảng MVP và các ràng buộc duy nhất quan trọng được khai báo."""
    expected_tables = {"users", "courses", "lessons", "enrollments", "lesson_progress"}
    assert expected_tables.issubset(Base.metadata.tables.keys())
    assert "purchases" not in Base.metadata.tables

    users_table = Base.metadata.tables["users"]
    assert users_table.c.email.unique is True

    enrollment_uniques = {
        tuple(col.name for col in constraint.columns)
        for constraint in Base.metadata.tables["enrollments"].constraints
        if isinstance(constraint, UniqueConstraint)
    }
    assert ("user_id", "course_id") in enrollment_uniques

    progress_uniques = {
        tuple(col.name for col in constraint.columns)
        for constraint in Base.metadata.tables["lesson_progress"].constraints
        if isinstance(constraint, UniqueConstraint)
    }
    assert ("user_id", "lesson_id") in progress_uniques


def test_production_config_rejects_weak_secrets(monkeypatch: MonkeyPatch) -> None:
    """Production không được phép dùng secret rỗng, ngắn hoặc giá trị mẫu."""
    monkeypatch.setenv("SECRET_KEY", "replace-with-a-strong-secret-key")
    monkeypatch.setenv("JWT_SECRET_KEY", "short-jwt")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)

    cfg = ProductionConfig()
    with pytest.raises(RuntimeError, match="Cấu hình production không an toàn"):
        cfg.validate_runtime_config(
            {
                "SECRET_KEY": cfg.SECRET_KEY,
                "JWT_SECRET_KEY": cfg.JWT_SECRET_KEY,
                "DEBUG": cfg.DEBUG,
            }
        )


def test_production_config_accepts_strong_config(monkeypatch: MonkeyPatch) -> None:
    """Production chấp nhận secret đủ dài và cấu hình DB rõ ràng."""
    monkeypatch.setenv("SECRET_KEY", "a" * 40)
    monkeypatch.setenv("JWT_SECRET_KEY", "b" * 40)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@db:5432/slearning")

    cfg = ProductionConfig()
    cfg.validate_runtime_config(
        {
            "SECRET_KEY": cfg.SECRET_KEY,
            "JWT_SECRET_KEY": cfg.JWT_SECRET_KEY,
            "DEBUG": cfg.DEBUG,
        }
    )
