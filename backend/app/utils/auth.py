"""Tiện ích xác thực JWT và kiểm tra phân quyền USER / ADMIN dùng lại cho các route.

Luồng xác thực khi client gọi một API yêu cầu đăng nhập:
1. Đọc header HTTP `Authorization: Bearer <token>`.
2. Giải mã JWT bằng `JWT_SECRET_KEY` (từ `.env`), chỉ cho phép thuật toán `HS256`
   và bắt buộc kiểm tra thời hạn `exp` cùng claim định danh `sub`.
3. Lấy `user_id` từ claim `sub` rồi truy vấn lại bảng `users` trong PostgreSQL
   để chắc chắn tài khoản còn tồn tại và lấy đúng `role` thật từ database.
4. Gắn đối tượng user vào `g.current_user` để route sử dụng.

Sự khác nhau giữa USER và ADMIN:
- `USER`: tài khoản người học mặc định (chỉ truy cập chức năng dành cho người học).
- `ADMIN`: tài khoản quản trị (được phép truy cập thêm các API quản trị như quản lý khóa học).

Vì sao không được tin `role` do Frontend gửi lên?
- Bất kỳ ai cũng có thể sửa dữ liệu JSON body, query string hoặc header từ trình duyệt/Postman.
- Backend luôn phải đọc `role` trực tiếp từ database để ngăn người dùng tự nâng quyền.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Any

import jwt
from flask import Response, current_app, g, jsonify, request
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.user import User, UserRole

AuthError = tuple[Response, int]


def extract_bearer_token() -> str | None:
    """Lấy chuỗi JWT từ HTTP Header theo đúng định dạng `Authorization: Bearer <token>`."""
    auth_header = request.headers.get("Authorization", "").strip()
    if not auth_header:
        return None

    parts = auth_header.split()
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
        return None
    return parts[1]


def get_authenticated_user() -> tuple[User | None, AuthError | None]:
    """Kiểm tra JWT và truy vấn lại người dùng trong database.

    Trả về `(user, None)` nếu hợp lệ, hoặc `(None, (json_response, 401))` nếu thất bại.
    """
    token = extract_bearer_token()
    if token is None:
        return (
            None,
            (jsonify({"error": "Thiếu hoặc sai định dạng Authorization Bearer token."}), 401),
        )

    secret_key = str(current_app.config["JWT_SECRET_KEY"])
    try:
        # Chỉ chấp nhận thuật toán HS256 (khớp lúc tạo token) và bắt buộc có claim exp, sub.
        payload = jwt.decode(
            token,
            secret_key,
            algorithms=["HS256"],
            options={"require": ["exp", "sub"]},
        )
    except jwt.ExpiredSignatureError:
        return (
            None,
            (jsonify({"error": "Token đã hết hạn. Vui lòng đăng nhập lại."}), 401),
        )
    except jwt.InvalidTokenError:
        return None, (jsonify({"error": "Token không hợp lệ."}), 401)

    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError):
        return None, (jsonify({"error": "Token không hợp lệ."}), 401)

    # Truy vấn lại database để xác nhận tài khoản còn tồn tại và lấy role mới nhất.
    session_factory: sessionmaker[Session] = current_app.extensions["db_session_factory"]
    with session_factory() as session:
        user = session.scalar(select(User).where(User.id == user_id))
        if user is None:
            return None, (jsonify({"error": "Tài khoản không tồn tại hoặc đã bị xóa."}), 401)
        return user, None


def login_required(view_func: Callable[..., Any]) -> Callable[..., Any]:
    """Decorator bắt buộc người dùng phải gửi JWT hợp lệ trước khi vào route."""

    @wraps(view_func)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        user, error = get_authenticated_user()
        if error is not None or user is None:
            return error
        g.current_user = user
        return view_func(*args, **kwargs)

    return wrapped


def roles_required(*allowed_roles: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator kiểm tra đăng nhập và đối chiếu `user.role` (từ database) với quyền cho phép."""

    def decorator(view_func: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(view_func)
        def wrapped(*args: Any, **kwargs: Any) -> Any:
            user, error = get_authenticated_user()
            if error is not None or user is None:
                return error

            # Luôn kiểm tra quyền dựa trên dữ liệu lấy từ database, không dùng dữ liệu từ client.
            if user.role not in allowed_roles:
                return jsonify({"error": "Bạn không có quyền truy cập tài nguyên này."}), 403

            g.current_user = user
            return view_func(*args, **kwargs)

        return wrapped

    return decorator


# Cách viết ngắn gọn để gắn cho các API chỉ dành riêng cho quản trị viên.
admin_required = roles_required(UserRole.ADMIN)
