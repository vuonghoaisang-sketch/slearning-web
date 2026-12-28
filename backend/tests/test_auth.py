"""Kiểm thử API đăng ký (/api/auth/register) và đăng nhập (/api/auth/login)."""

from __future__ import annotations

import bcrypt
import jwt
import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.user import User, UserRole


def _register_sample_user(
    client: FlaskClient,
    *,
    username: str = "sinhvien01",
    email: str = "sinhvien01@example.com",
    password: str = "matkhau123",
) -> None:
    """Hàm hỗ trợ tạo nhanh một tài khoản mẫu trong bài test."""
    response = client.post(
        "/api/auth/register",
        json={"username": username, "email": email, "password": password},
    )
    assert response.status_code == 201


def test_register_success_hashes_password_and_sets_user_role(
    app: Flask,
    client: FlaskClient,
) -> None:
    """Đăng ký hợp lệ trả HTTP 201, gán role USER và lưu mật khẩu dạng bcrypt hash."""
    raw_password = "MatKhauManh123"
    response = client.post(
        "/api/auth/register",
        json={
            "username": "nguyenvana",
            "email": "NguyenVanA@Example.com",
            "password": raw_password,
        },
    )

    assert response.status_code == 201
    payload = response.get_json()
    assert payload is not None
    assert payload["user"]["username"] == "nguyenvana"
    assert payload["user"]["email"] == "nguyenvana@example.com"
    assert payload["user"]["role"] == UserRole.USER
    assert "password_hash" not in payload["user"]
    assert "password" not in payload["user"]

    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        user = session.scalar(select(User).where(User.email == "nguyenvana@example.com"))
        assert user is not None
        assert user.password_hash != raw_password
        assert user.password_hash.startswith("$2")
        assert bcrypt.checkpw(raw_password.encode("utf-8"), user.password_hash.encode("utf-8"))


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"username": "abc"},
        {"email": "a@example.com", "password": "password123"},
        {"username": "abc", "password": "password123"},
        {"username": "abc", "email": "a@example.com"},
        {"username": "   ", "email": "a@example.com", "password": "password123"},
    ],
)
def test_register_missing_fields_returns_400(client: FlaskClient, body: dict[str, str]) -> None:
    """Thiếu username, email hoặc password phải trả HTTP 400."""
    response = client.post("/api/auth/register", json=body)
    assert response.status_code == 400


def test_register_invalid_email_returns_400(client: FlaskClient) -> None:
    """Email sai định dạng phải trả HTTP 400."""
    response = client.post(
        "/api/auth/register",
        json={"username": "sinhvien01", "email": "khong-phai-email", "password": "password123"},
    )
    assert response.status_code == 400


def test_register_short_password_returns_400(client: FlaskClient) -> None:
    """Mật khẩu ngắn hơn độ dài tối thiểu phải trả HTTP 400."""
    response = client.post(
        "/api/auth/register",
        json={"username": "sinhvien01", "email": "sv@example.com", "password": "123"},
    )
    assert response.status_code == 400


def test_register_duplicate_email_returns_409(client: FlaskClient) -> None:
    """Không cho đăng ký trùng email (không phân biệt chữ hoa/thường)."""
    _register_sample_user(client, username="user_one", email="dup@example.com")

    response = client.post(
        "/api/auth/register",
        json={"username": "user_two", "email": "DUP@example.com", "password": "password123"},
    )
    assert response.status_code == 409


def test_register_duplicate_username_returns_409(client: FlaskClient) -> None:
    """Không cho đăng ký trùng username."""
    _register_sample_user(client, username="trungten", email="one@example.com")

    response = client.post(
        "/api/auth/register",
        json={"username": "trungten", "email": "two@example.com", "password": "password123"},
    )
    assert response.status_code == 409


def test_register_ignores_admin_role_from_client(app: Flask, client: FlaskClient) -> None:
    """Dù client gửi role ADMIN, tài khoản vẫn chỉ được cấp quyền USER."""
    response = client.post(
        "/api/auth/register",
        json={
            "username": "fakeadmin",
            "email": "fakeadmin@example.com",
            "password": "password123",
            "role": "ADMIN",
        },
    )

    assert response.status_code == 201
    payload = response.get_json()
    assert payload is not None
    assert payload["user"]["role"] == UserRole.USER

    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        user = session.scalar(select(User).where(User.email == "fakeadmin@example.com"))
        assert user is not None
        assert user.role == UserRole.USER


def test_login_success_returns_valid_jwt_with_expiry(app: Flask, client: FlaskClient) -> None:
    """Đăng nhập đúng trả HTTP 200, user cơ bản (không password_hash) và JWT có hạn."""
    _register_sample_user(
        client,
        username="hocvien01",
        email="hocvien01@example.com",
        password="MatKhauDung123",
    )

    response = client.post(
        "/api/auth/login",
        json={"email": "HocVien01@Example.com", "password": "MatKhauDung123"},
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload is not None
    assert payload["token_type"] == "Bearer"
    assert payload["user"]["username"] == "hocvien01"
    assert payload["user"]["email"] == "hocvien01@example.com"
    assert payload["user"]["role"] == UserRole.USER
    assert "password_hash" not in payload["user"]

    decoded = jwt.decode(
        payload["access_token"],
        app.config["JWT_SECRET_KEY"],
        algorithms=["HS256"],
    )
    assert decoded["sub"] == str(payload["user"]["id"])
    assert decoded["username"] == "hocvien01"
    assert decoded["role"] == UserRole.USER
    assert decoded["exp"] > decoded["iat"]
    assert "password" not in decoded
    assert "password_hash" not in decoded


def test_login_wrong_password_and_unknown_email_return_same_error(client: FlaskClient) -> None:
    """Sai mật khẩu và email không tồn tại phải trả cùng lỗi 401 chung."""
    _register_sample_user(
        client,
        username="hocvien02",
        email="hocvien02@example.com",
        password="MatKhauDung123",
    )

    wrong_pw = client.post(
        "/api/auth/login",
        json={"email": "hocvien02@example.com", "password": "SaiMatKhau999"},
    )
    unknown_email = client.post(
        "/api/auth/login",
        json={"email": "khongtontai@example.com", "password": "MatKhauDung123"},
    )

    assert wrong_pw.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_pw.get_json() == unknown_email.get_json()


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"email": "a@example.com"},
        {"password": "password123"},
        {"email": "", "password": "password123"},
    ],
)
def test_login_missing_fields_returns_400(client: FlaskClient, body: dict[str, str]) -> None:
    """Thiếu email hoặc password khi đăng nhập phải trả HTTP 400."""
    response = client.post("/api/auth/login", json=body)
    assert response.status_code == 400
