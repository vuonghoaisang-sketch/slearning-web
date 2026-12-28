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
        "email": user.email,
        "role": user.role,
    }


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

    Dữ liệu JSON nhận từ Frontend/Android: `{ "username", "email", "password" }`.
    Dù client có gửi thêm trường `"role": "ADMIN"`, backend vẫn bỏ qua và luôn gán `USER`.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Dữ liệu gửi lên phải là JSON hợp lệ."}), 400

    raw_username = data.get("username")
    raw_email = data.get("email")
    raw_password = data.get("password")

    if (
        not isinstance(raw_username, str)
        or not isinstance(raw_email, str)
        or not isinstance(raw_password, str)
    ):
        return jsonify({"error": "Vui lòng nhập đầy đủ username, email và password."}), 400

    # Chuẩn hóa username và email; giữ nguyên password để không làm sai lệch ký tự người dùng nhập.
    username = raw_username.strip()
    email = raw_email.strip().lower()
    password = raw_password

    if not username or not email or not password:
        return jsonify({"error": "Vui lòng nhập đầy đủ username, email và password."}), 400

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

        if session.scalar(select(User.id).where(User.username == username)) is not None:
            return jsonify({"error": "Username này đã được sử dụng."}), 409

        # Luôn gán role = USER cho đăng ký công khai, không tin tưởng trường role từ client.
        new_user = User(
            username=username,
            full_name=username,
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
