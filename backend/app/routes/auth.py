"""Các API xác thực người dùng: đăng ký (register) và đăng nhập (login).

File này xử lý trực tiếp hai endpoint công khai:
- `POST /api/auth/register`: tạo tài khoản người học mới (`role = USER`) trong bảng `users`.
- `POST /api/auth/login`: kiểm tra mật khẩu bằng bcrypt và cấp JWT có thời hạn.

Nguyên tắc bảo mật cơ bản:
- Không bao giờ lưu mật khẩu gốc (plain text); luôn băm bằng bcrypt trước khi ghi vào database.
- Không trả về `password_hash` trong bất kỳ API response nào.
- Không đưa mật khẩu vào payload JWT.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from flask import Blueprint, Response, current_app, g, jsonify, request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.models.user import User, UserRole
from app.utils.auth import login_required

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

# Biểu thức kiểm tra định dạng email ở mức cơ bản (có ký tự @ và tên miền chứa dấu chấm).
_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_USERNAME_MIN_LENGTH = 3
_USERNAME_MAX_LENGTH = 50
_FULL_NAME_MIN_LENGTH = 2
_FULL_NAME_MAX_LENGTH = 120
_PASSWORD_MIN_LENGTH = 8
_INVALID_CREDENTIALS_MESSAGE = "Email hoặc mật khẩu không chính xác."


def _get_session() -> Session:
    """Tạo SQLAlchemy Session từ session factory đã gắn vào Flask app."""
    session_factory: sessionmaker[Session] = current_app.extensions["db_session_factory"]
    return session_factory()


def _serialize_user(user: User) -> dict[str, int | str]:
    """Chuyển đối tượng User thành JSON an toàn, tuyệt đối không trả password_hash."""
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
    }


def _generate_unique_username(session: Session, email: str) -> str:
    """Tự sinh username duy nhất từ phần trước dấu @ của email (cho Flutter chỉ nhập họ tên)."""
    local_part = email.split("@", 1)[0].lower()
    base = re.sub(r"[^a-z0-9_]+", "_", local_part).strip("_")
    if len(base) < _USERNAME_MIN_LENGTH:
        base = f"{base}user" if base else "user"
    base = base[: _USERNAME_MAX_LENGTH - 10]

    candidate = base
    suffix = 2
    while session.scalar(select(User.id).where(User.username == candidate)) is not None:
        candidate = f"{base}_{suffix}"
        suffix += 1
    return candidate


def _create_access_token(user: User) -> str:
    """Tạo JWT (chuẩn HS256) chứa thông tin định danh và thời hạn hết hạn.

    Luồng tạo token:
    1. Lấy thời điểm hiện tại theo UTC (`iat`) và cộng thêm số giờ hết hạn (`exp`).
    2. Đóng gói các claim cần thiết: `sub` (id người dùng dạng chuỗi), `username`, `role`.
    3. Ký token bằng `JWT_SECRET_KEY` đọc từ cấu hình `.env` (không ghi log secret hay password).
    """
    now = datetime.now(UTC)
    expires_hours = int(current_app.config.get("JWT_EXPIRES_HOURS", 24))
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role,
        "iat": now,
        "exp": now + timedelta(hours=expires_hours),
    }
    secret_key = str(current_app.config["JWT_SECRET_KEY"])
    return jwt.encode(payload, secret_key, algorithm="HS256")


@auth_bp.post("/register")
def register() -> tuple[Response, int]:
    """Đăng ký tài khoản người học mới và lưu vào bảng `users`.

    Hỗ trợ tương thích cả hai phía:
    - Website: `{ "username", "email", "password" }` (không có `full_name`).
    - Flutter: `{ "full_name", "email", "password" }` (không bắt nhập `username`).
    Dù client có gửi thêm trường `"role": "ADMIN"`, backend vẫn bỏ qua và luôn gán `USER`.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Dữ liệu gửi lên phải là JSON hợp lệ."}), 400

    raw_username = data.get("username")
    raw_full_name = data.get("full_name")
    raw_email = data.get("email")
    raw_password = data.get("password")

    if not isinstance(raw_email, str) or not isinstance(raw_password, str):
        return jsonify({"error": "Vui lòng nhập đầy đủ họ tên/username, email và password."}), 400

    has_username = isinstance(raw_username, str) and bool(raw_username.strip())
    has_full_name = isinstance(raw_full_name, str) and bool(raw_full_name.strip())

    if not has_username and not has_full_name:
        return jsonify({"error": "Vui lòng nhập đầy đủ họ tên/username, email và password."}), 400

    # Chuẩn hóa email; giữ nguyên password để không làm sai lệch ký tự người dùng nhập.
    email = raw_email.strip().lower()
    password = raw_password

    if not email or not password:
        return jsonify({"error": "Vui lòng nhập đầy đủ họ tên/username, email và password."}), 400

    username: str | None = None
    if has_username:
        assert isinstance(raw_username, str)
        username = raw_username.strip()
        if not (_USERNAME_MIN_LENGTH <= len(username) <= _USERNAME_MAX_LENGTH):
            return (
                jsonify(
                    {
                        "error": (
                            f"Username phải có độ dài từ {_USERNAME_MIN_LENGTH} "
                            f"đến {_USERNAME_MAX_LENGTH} ký tự."
                        )
                    }
                ),
                400,
            )

    if has_full_name:
        assert isinstance(raw_full_name, str)
        full_name = raw_full_name.strip()
        if not (_FULL_NAME_MIN_LENGTH <= len(full_name) <= _FULL_NAME_MAX_LENGTH):
            return (
                jsonify(
                    {
                        "error": (
                            f"Họ và tên phải có độ dài từ {_FULL_NAME_MIN_LENGTH} "
                            f"đến {_FULL_NAME_MAX_LENGTH} ký tự."
                        )
                    }
                ),
                400,
            )
    else:
        full_name = username or ""

    if not _EMAIL_PATTERN.match(email):
        return jsonify({"error": "Email không đúng định dạng."}), 400

    if len(password) < _PASSWORD_MIN_LENGTH:
        return (
            jsonify({"error": f"Mật khẩu phải có ít nhất {_PASSWORD_MIN_LENGTH} ký tự."}),
            400,
        )

    # Mã hóa mật khẩu bằng bcrypt kèm salt ngẫu nhiên trước khi lưu.
    # Vì sao không lưu mật khẩu gốc? Nếu database bị lộ, kẻ xấu không thể đọc trực tiếp mật khẩu.
    password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    session = _get_session()
    try:
        # Dùng truy vấn tham số hóa của SQLAlchemy để tránh lỗi SQL Injection.
        if session.scalar(select(User.id).where(User.email == email)) is not None:
            return jsonify({"error": "Email này đã được sử dụng."}), 409

        if username is not None:
            if session.scalar(select(User.id).where(User.username == username)) is not None:
                return jsonify({"error": "Username này đã được sử dụng."}), 409
            final_username = username
        else:
            final_username = _generate_unique_username(session, email)

        # Luôn gán role = USER cho đăng ký công khai, không tin tưởng trường role từ client.
        new_user = User(
            username=final_username,
            full_name=full_name,
            email=email,
            password_hash=password_hash,
            role=UserRole.USER,
        )
        session.add(new_user)
        session.commit()
        session.refresh(new_user)
        return (
            jsonify(
                {
                    "message": "Đăng ký tài khoản thành công.",
                    "user": _serialize_user(new_user),
                }
            ),
            201,
        )
    except IntegrityError:
        # Xử lý tình huống hai request đăng ký trùng email/username cùng lúc.
        session.rollback()
        return jsonify({"error": "Username hoặc email đã được sử dụng."}), 409
    finally:
        session.close()


@auth_bp.post("/login")
def login() -> tuple[Response, int]:
    """Đăng nhập bằng email và password, trả về JWT nếu thông tin chính xác.

    Khi email không tồn tại hoặc mật khẩu sai đều trả cùng một thông báo chung
    để tránh tiết lộ email đó đã đăng ký trong hệ thống hay chưa.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Dữ liệu gửi lên phải là JSON hợp lệ."}), 400

    raw_email = data.get("email")
    raw_password = data.get("password")

    if not isinstance(raw_email, str) or not isinstance(raw_password, str):
        return jsonify({"error": "Vui lòng nhập đầy đủ email và password."}), 400

    email = raw_email.strip().lower()
    password = raw_password

    if not email or not password:
        return jsonify({"error": "Vui lòng nhập đầy đủ email và password."}), 400

    session = _get_session()
    try:
        user = session.scalar(select(User).where(User.email == email))
        if user is None:
            return jsonify({"error": _INVALID_CREDENTIALS_MESSAGE}), 401

        # So sánh mật khẩu người dùng nhập với chuỗi hash bcrypt lưu trong bảng `users`.
        is_valid_password = bcrypt.checkpw(
            password.encode("utf-8"),
            user.password_hash.encode("utf-8"),
        )
        if not is_valid_password:
            return jsonify({"error": _INVALID_CREDENTIALS_MESSAGE}), 401

        access_token = _create_access_token(user)
        return (
            jsonify(
                {
                    "message": "Đăng nhập thành công.",
                    "access_token": access_token,
                    "token_type": "Bearer",
                    "user": _serialize_user(user),
                }
            ),
            200,
        )
    finally:
        session.close()


@auth_bp.get("/me")
@login_required
def get_current_user_profile() -> tuple[Response, int]:
    """Trả thông tin cơ bản của tài khoản đang đăng nhập dựa trên JWT hợp lệ.

    Decorator `@login_required` đã xác thực token từ header `Authorization: Bearer <token>`,
    truy vấn lại user trong database và gắn vào `g.current_user`.
    """
    current_user: User = g.current_user
    return jsonify({"user": _serialize_user(current_user)}), 200


@auth_bp.put("/change-password")
@login_required
def change_password() -> tuple[Response, int]:
    """Đổi mật khẩu cho tài khoản đang đăng nhập.

    Request JSON: `{ "current_password", "new_password" }`.
    - Kiểm tra mật khẩu hiện tại bằng bcrypt trước khi cập nhật `password_hash`.
    - Trả HTTP 400 nếu sai mật khẩu hiện tại (để phân biệt với HTTP 401 hết hạn JWT).
    - Không bao giờ trả mật khẩu hoặc `password_hash` trong response.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Dữ liệu gửi lên phải là JSON hợp lệ."}), 400

    raw_current = data.get("current_password")
    raw_new = data.get("new_password")

    if not isinstance(raw_current, str) or not isinstance(raw_new, str):
        return jsonify({"error": "Vui lòng nhập đầy đủ mật khẩu hiện tại và mật khẩu mới."}), 400

    if not raw_current or not raw_new:
        return jsonify({"error": "Vui lòng nhập đầy đủ mật khẩu hiện tại và mật khẩu mới."}), 400

    if len(raw_new) < _PASSWORD_MIN_LENGTH:
        return (
            jsonify({"error": f"Mật khẩu mới phải có ít nhất {_PASSWORD_MIN_LENGTH} ký tự."}),
            400,
        )

    current_user: User = g.current_user
    session = _get_session()
    try:
        user = session.scalar(select(User).where(User.id == current_user.id))
        if user is None:
            return jsonify({"error": "Tài khoản không tồn tại hoặc đã bị xóa."}), 401

        is_valid_current = bcrypt.checkpw(
            raw_current.encode("utf-8"),
            user.password_hash.encode("utf-8"),
        )
        if not is_valid_current:
            return jsonify({"error": "Mật khẩu hiện tại không chính xác."}), 400

        user.password_hash = bcrypt.hashpw(
            raw_new.encode("utf-8"),
            bcrypt.gensalt(),
        ).decode("utf-8")
        session.commit()
        return jsonify({"message": "Đổi mật khẩu thành công."}), 200
    finally:
        session.close()
