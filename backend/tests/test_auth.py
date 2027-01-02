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


def test_register_with_full_name_auto_generates_unique_username(
    app: Flask,
    client: FlaskClient,
) -> None:
    """Flutter chỉ gửi full_name/email/password: lưu đúng full_name và tự sinh username duy nhất."""
    res1 = client.post(
        "/api/auth/register",
        json={
            "full_name": "Nguyễn Minh Anh",
            "email": "minhanh@gmail.com",
            "password": "password123",
        },
    )
    res2 = client.post(
        "/api/auth/register",
        json={
            "full_name": "Trần Minh Anh",
            "email": "minhanh@yahoo.com",
            "password": "password123",
        },
    )

    assert res1.status_code == 201
    assert res2.status_code == 201

    user1 = res1.get_json()["user"]
    user2 = res2.get_json()["user"]
    assert user1["full_name"] == "Nguyễn Minh Anh"
    assert user2["full_name"] == "Trần Minh Anh"
    assert user1["username"] != user2["username"]
    assert user1["role"] == UserRole.USER
    assert user2["role"] == UserRole.USER


def test_me_endpoint_returns_full_name_and_requires_jwt(client: FlaskClient) -> None:
    """GET /api/auth/me yêu cầu JWT và trả về full_name cùng role."""
    assert client.get("/api/auth/me").status_code == 401

    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Lê Thu Hà",
            "email": "thuha@example.com",
            "password": "password123",
        },
    )
    assert reg.status_code == 201

    login_res = client.post(
        "/api/auth/login",
        json={"email": "thuha@example.com", "password": "password123"},
    )
    assert login_res.status_code == 200
    token = login_res.get_json()["access_token"]

    me_res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    me_user = me_res.get_json()["user"]
    assert me_user["full_name"] == "Lê Thu Hà"
    assert me_user["email"] == "thuha@example.com"
    assert me_user["role"] == UserRole.USER
    assert "password_hash" not in me_user


def test_change_password_success_and_relogin(client: FlaskClient) -> None:
    """Đổi mật khẩu đúng cập nhật hash; đăng nhập bằng mật khẩu mới OK, mật khẩu cũ bị 401."""
    _register_sample_user(
        client,
        username="doimatkhau01",
        email="dmk01@example.com",
        password="OldPassword123",
    )
    login_res = client.post(
        "/api/auth/login",
        json={"email": "dmk01@example.com", "password": "OldPassword123"},
    )
    token = login_res.get_json()["access_token"]

    change_res = client.put(
        "/api/auth/change-password",
        json={"current_password": "OldPassword123", "new_password": "NewPassword456"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert change_res.status_code == 200
    body = change_res.get_json()
    assert body["message"] == "Đổi mật khẩu thành công."
    assert "password" not in body
    assert "password_hash" not in body

    old_login = client.post(
        "/api/auth/login",
        json={"email": "dmk01@example.com", "password": "OldPassword123"},
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/api/auth/login",
        json={"email": "dmk01@example.com", "password": "NewPassword456"},
    )
    assert new_login.status_code == 200


def test_change_password_validation_and_wrong_current(client: FlaskClient) -> None:
    """Từ chối đổi mật khẩu khi thiếu JWT, sai mật khẩu hiện tại, hoặc mật khẩu mới < 8 ký tự."""
    assert (
        client.put(
            "/api/auth/change-password",
            json={"current_password": "OldPassword123", "new_password": "NewPassword456"},
        ).status_code
        == 401
    )

    _register_sample_user(
        client,
        username="doimatkhau02",
        email="dmk02@example.com",
        password="OldPassword123",
    )
    token = client.post(
        "/api/auth/login",
        json={"email": "dmk02@example.com", "password": "OldPassword123"},
    ).get_json()["access_token"]

    wrong_current = client.put(
        "/api/auth/change-password",
        json={"current_password": "SaiMatKhau123", "new_password": "NewPassword456"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert wrong_current.status_code == 400
    assert "không chính xác" in wrong_current.get_json()["error"]

    short_new = client.put(
        "/api/auth/change-password",
        json={"current_password": "OldPassword123", "new_password": "short"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert short_new.status_code == 400


def test_login_returns_correct_role_for_admin_and_user(app: Flask, client: FlaskClient) -> None:
    """Đăng nhập phân biệt đúng role USER và ADMIN từ database."""
    _register_sample_user(
        client,
        username="normaluser",
        email="normaluser@example.com",
        password="UserPass123",
    )

    pw_hash = bcrypt.hashpw(b"AdminPass123", bcrypt.gensalt()).decode("utf-8")
    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]
    with session_factory() as session:
        session.add(
            User(
                username="rootadmin",
                full_name="Quản trị viên",
                email="rootadmin@example.com",
                password_hash=pw_hash,
                role=UserRole.ADMIN,
            )
        )
        session.commit()

    user_login = client.post(
        "/api/auth/login",
        json={"email": "normaluser@example.com", "password": "UserPass123"},
    )
    admin_login = client.post(
        "/api/auth/login",
        json={"email": "rootadmin@example.com", "password": "AdminPass123"},
    )

    assert user_login.status_code == 200
    assert user_login.get_json()["user"]["role"] == UserRole.USER
    assert admin_login.status_code == 200
    assert admin_login.get_json()["user"]["role"] == UserRole.ADMIN
    assert admin_login.get_json()["user"]["full_name"] == "Quản trị viên"
