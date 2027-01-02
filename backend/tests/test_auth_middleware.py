"""Kiểm thử xác thực JWT, endpoint GET /api/auth/me và phân quyền USER / ADMIN."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
import pytest
from flask import Flask, Response, g, jsonify
from flask.testing import FlaskClient
from sqlalchemy import delete
from sqlalchemy.orm import Session, sessionmaker

from app.models.user import User, UserRole
from app.utils.auth import admin_required


def _create_user_in_db(
    app: Flask,
    *,
    username: str,
    email: str,
    password: str = "MatKhauManh123",
    role: str = UserRole.USER,
) -> User:
    """Tạo trực tiếp một bản ghi User trong SQLite test (hữu ích để tạo tài khoản ADMIN thử)."""
    password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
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


def _make_token(
    app: Flask,
    *,
    sub: str,
    role: str = UserRole.USER,
    secret: str | None = None,
    algorithm: str = "HS256",
    expires_delta: timedelta = timedelta(hours=1),
    include_exp: bool = True,
) -> str:
    """Sinh JWT phục vụ từng tình huống kiểm thử (hợp lệ, hết hạn, sai chữ ký...)."""
    now = datetime.now(UTC)
    payload: dict[str, object] = {"sub": sub, "role": role, "iat": now}
    if include_exp:
        payload["exp"] = now + expires_delta
    signing_key = secret if secret is not None else str(app.config["JWT_SECRET_KEY"])
    return jwt.encode(payload, signing_key, algorithm=algorithm)


def _register_admin_test_route(app: Flask) -> None:
    """Gắn tạm một route chỉ dành cho ADMIN để kiểm thử decorator `@admin_required`."""

    @app.post("/api/test-admin-only")
    @admin_required
    def admin_only_view() -> tuple[Response, int]:
        return jsonify({"ok": True, "role": g.current_user.role}), 200


def test_me_success_returns_user_without_password_hash(app: Flask, client: FlaskClient) -> None:
    """GET /api/auth/me với JWT hợp lệ trả đúng thông tin cơ bản và không có password_hash."""
    user = _create_user_in_db(app, username="sinhvien01", email="sv01@example.com")
    token = _make_token(app, sub=str(user.id))

    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    payload = response.get_json()
    assert payload is not None
    assert payload["user"] == {
        "id": user.id,
        "username": "sinhvien01",
        "full_name": "sinhvien01",
        "email": "sv01@example.com",
        "role": UserRole.USER,
    }
    assert "password_hash" not in payload["user"]


def test_me_missing_token_returns_401(client: FlaskClient) -> None:
    """Không gửi header Authorization phải trả HTTP 401."""
    response = client.get("/api/auth/me")
    assert response.status_code == 401


@pytest.mark.parametrize(
    "header_value",
    [
        "",
        "Token abcdef",
        "Bearer",
        "Bearer token1 token2",
        "Basic dXNlcjpwYXNz",
    ],
)
def test_me_malformed_authorization_header_returns_401(
    client: FlaskClient,
    header_value: str,
) -> None:
    """Header Authorization sai định dạng Bearer phải trả HTTP 401."""
    response = client.get("/api/auth/me", headers={"Authorization": header_value})
    assert response.status_code == 401


def test_me_wrong_signature_returns_401(app: Flask, client: FlaskClient) -> None:
    """Token ký bằng secret khác phải bị từ chối (HTTP 401)."""
    user = _create_user_in_db(app, username="sinhvien02", email="sv02@example.com")
    bad_token = _make_token(
        app,
        sub=str(user.id),
        secret="wrong-secret-key-at-least-32-bytes-long",
    )

    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {bad_token}"})
    assert response.status_code == 401


def test_me_wrong_algorithm_returns_401(app: Flask, client: FlaskClient) -> None:
    """Token dùng thuật toán khác HS256 phải bị từ chối (HTTP 401)."""
    user = _create_user_in_db(app, username="sinhvien03", email="sv03@example.com")
    hs512_token = _make_token(
        app,
        sub=str(user.id),
        secret="another-secret-key-long-enough-for-hs512-algorithm-check-0123456789",
        algorithm="HS512",
    )

    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {hs512_token}"})
    assert response.status_code == 401


def test_me_expired_token_returns_401(app: Flask, client: FlaskClient) -> None:
    """Token đã hết hạn phải bị từ chối (HTTP 401)."""
    user = _create_user_in_db(app, username="sinhvien04", email="sv04@example.com")
    expired_token = _make_token(app, sub=str(user.id), expires_delta=timedelta(minutes=-5))

    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
    assert response.status_code == 401


def test_me_missing_exp_claim_returns_401(app: Flask, client: FlaskClient) -> None:
    """Token thiếu claim exp phải bị từ chối (HTTP 401)."""
    user = _create_user_in_db(app, username="sinhvien05", email="sv05@example.com")
    token_without_exp = _make_token(app, sub=str(user.id), include_exp=False)

    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token_without_exp}"})
    assert response.status_code == 401


def test_me_non_integer_sub_returns_401(app: Flask, client: FlaskClient) -> None:
    """Token có claim sub không phải ID số nguyên hợp lệ phải trả HTTP 401."""
    token = _make_token(app, sub="not-an-integer")

    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_me_deleted_user_returns_401(app: Flask, client: FlaskClient) -> None:
    """Token còn hạn nhưng user đã bị xóa khỏi database phải bị từ chối (HTTP 401)."""
    user = _create_user_in_db(app, username="sinhvien_xoa", email="deleted@example.com")
    token = _make_token(app, sub=str(user.id))

    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        session.execute(delete(User).where(User.id == user.id))
        session.commit()

    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_user_cannot_access_admin_route(app: Flask, client: FlaskClient) -> None:
    """Tài khoản USER gọi API yêu cầu quyền ADMIN phải nhận HTTP 403."""
    _register_admin_test_route(app)
    user = _create_user_in_db(app, username="hocvien_thuong", email="user@example.com")
    token = _make_token(app, sub=str(user.id), role=UserRole.USER)

    response = client.post("/api/test-admin-only", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


def test_admin_can_access_admin_route(app: Flask, client: FlaskClient) -> None:
    """Tài khoản ADMIN (trong database) gọi API quản trị được phép truy cập (HTTP 200)."""
    _register_admin_test_route(app)
    admin = _create_user_in_db(
        app,
        username="quantrivien",
        email="admin@example.com",
        role=UserRole.ADMIN,
    )
    token = _make_token(app, sub=str(admin.id), role=UserRole.ADMIN)

    response = client.post("/api/test-admin-only", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.get_json() == {"ok": True, "role": UserRole.ADMIN}


def test_user_cannot_escalate_role_via_request_or_claim(app: Flask, client: FlaskClient) -> None:
    """Dù client gửi role ADMIN qua body/query/header hoặc claim token, DB vẫn quyết định quyền."""
    _register_admin_test_route(app)
    user = _create_user_in_db(
        app,
        username="thunangquyen",
        email="escalate@example.com",
        role=UserRole.USER,
    )
    # Cố tình nhét role ADMIN vào claim token trong khi DB vẫn lưu USER.
    forged_claim_token = _make_token(app, sub=str(user.id), role=UserRole.ADMIN)

    response = client.post(
        "/api/test-admin-only?role=ADMIN",
        json={"role": "ADMIN"},
        headers={"Authorization": f"Bearer {forged_claim_token}", "X-Role": "ADMIN"},
    )
    assert response.status_code == 403
