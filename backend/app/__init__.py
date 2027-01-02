"""Gói ứng dụng Flask cho Backend Slearning Web.

Luồng khởi tạo chính:
1. Nạp biến môi trường từ file `.env` ở thư mục gốc repository (nếu có).
2. Chọn cấu hình theo `FLASK_ENV` (development / testing / production).
3. Khởi tạo SQLAlchemy Engine và Session factory gắn vào `app.extensions`.
4. Đăng ký các Blueprint route (hiện có `/api/health`), CORS và xử lý lỗi JSON.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, Response, jsonify, request
from flask.json.provider import DefaultJSONProvider
from werkzeug.exceptions import HTTPException

# Nạp biến môi trường từ .env ở thư mục gốc TRƯỚC khi import app.config.
# override=False để không ghi đè biến môi trường do hệ thống/CI/Docker truyền vào.
ROOT_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
if ROOT_ENV_PATH.exists():
    load_dotenv(ROOT_ENV_PATH, override=False)

from app.config import get_config_class  # noqa: E402
from app.extensions import init_db  # noqa: E402
from app.routes.admin_courses import admin_courses_bp  # noqa: E402
from app.routes.admin_lessons import admin_lessons_bp  # noqa: E402
from app.routes.auth import auth_bp  # noqa: E402
from app.routes.cart import cart_bp  # noqa: E402
from app.routes.courses import courses_bp  # noqa: E402
from app.routes.enrollments import enrollments_bp  # noqa: E402
from app.routes.health import health_bp  # noqa: E402
from app.routes.lessons import lessons_bp  # noqa: E402


def create_app(config_name: str | None = None) -> Flask:
    """Khởi tạo và cấu hình ứng dụng Flask (Application Factory)."""
    app = Flask(__name__)

    env_name = config_name or os.getenv("FLASK_ENV") or "development"
    config_class = get_config_class(env_name)
    app.config.from_object(config_class)
    config_class.validate_runtime_config(app.config)

    # Giữ nguyên ký tự tiếng Việt trong JSON response thay vì mã hóa Unicode escape.
    if isinstance(app.json, DefaultJSONProvider):
        app.json.ensure_ascii = False

    # Khởi tạo kết nối SQLAlchemy dùng chung trong toàn bộ ứng dụng.
    init_db(app)

    # Đăng ký các Blueprint route.
    app.register_blueprint(health_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(courses_bp)
    app.register_blueprint(cart_bp)
    app.register_blueprint(admin_courses_bp)
    app.register_blueprint(admin_lessons_bp)
    app.register_blueprint(enrollments_bp)
    app.register_blueprint(lessons_bp)

    # Thiết lập CORS cơ bản cho các endpoint /api/* phục vụ Frontend tách riêng.
    _register_cors_handlers(app)

    # Trả về lỗi dạng JSON nhất quán cho các endpoint /api/*.
    _register_error_handlers(app)

    return app


def _register_cors_handlers(app: Flask) -> None:
    """Thêm header CORS cho các origin được phép trong cấu hình."""

    @app.after_request
    def add_cors_headers(response: Response) -> Response:
        if not request.path.startswith("/api/"):
            return response

        allowed_origins: list[str] = app.config.get("CORS_ORIGINS", [])
        origin = request.headers.get("Origin")

        if origin and ("*" in allowed_origins or origin in allowed_origins):
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Vary"] = "Origin"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
            response.headers["Access-Control-Allow-Methods"] = (
                "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            )

        return response


def _register_error_handlers(app: Flask) -> None:
    """Xử lý lỗi chuẩn JSON cho REST API, tránh lộ stack trace ra client."""

    @app.errorhandler(HTTPException)
    def handle_http_exception(error: HTTPException) -> tuple[Response, int]:
        if request.path.startswith("/api/"):
            return (
                jsonify(
                    {
                        "error": error.name,
                        "message": error.description,
                        "status_code": error.code or 500,
                    }
                ),
                error.code or 500,
            )
        return jsonify({"error": error.name}), error.code or 500

    @app.errorhandler(Exception)
    def handle_unexpected_exception(error: Exception) -> tuple[Response, int]:
        app.logger.exception("Lỗi hệ thống chưa được xử lý: %s", error)
        return (
            jsonify(
                {
                    "error": "Internal Server Error",
                    "message": "Đã xảy ra lỗi máy chủ. Vui lòng thử lại sau.",
                    "status_code": 500,
                }
            ),
            500,
        )
