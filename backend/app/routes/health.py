"""Endpoint kiểm tra tình trạng hoạt động của Backend REST API.

Cả giao diện Website (`frontend/assets/js/main.js`), ứng dụng Android và CI đều có thể
gọi `GET /api/health` để xác nhận Backend đang chạy và kiểm tra kết nối PostgreSQL.
"""

from __future__ import annotations

from flask import Blueprint, Response, current_app, jsonify

from app.extensions import check_db_connection

health_bp = Blueprint("health", __name__, url_prefix="/api")


@health_bp.get("/health")
def health_check() -> tuple[Response, int]:
    """Trả về trạng thái máy chủ API và kết nối cơ sở dữ liệu."""
    db_ok, db_status = check_db_connection(current_app)

    payload: dict[str, str] = {
        "status": "ok",
        "service": str(current_app.config.get("APP_NAME", "slearning-web-api")),
        "version": str(current_app.config.get("APP_VERSION", "0.1.0")),
        "environment": str(current_app.config.get("ENV_NAME", "unknown")),
        "database": db_status,
    }
    if not db_ok:
        payload["database_message"] = "Không thể kết nối cơ sở dữ liệu."

    return jsonify(payload), 200
