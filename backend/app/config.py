"""Cấu hình ứng dụng Backend Slearning Web theo từng môi trường.

Dữ liệu cấu hình đi từ file `.env` (hoặc biến môi trường của hệ điều hành / Docker / CI)
vào `build_database_url()` và các lớp Config bên dưới, sau đó Flask nạp vào `app.config`.
Lưu ý: khi thêm biến môi trường mới, hãy cập nhật đồng bộ `.env.example` và README.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote_plus

_WEAK_SECRET_VALUES = frozenset(
    {
        "dev-only-change-me",
        "dev-jwt-only-change-me",
        "replace-with-a-strong-secret-key",
        "replace-with-a-strong-jwt-secret-key",
        "test-secret-key",
        "test-jwt-secret-key",
        "test-jwt-secret-key-at-least-32-bytes",
        "secret",
        "changeme",
    }
)
_MIN_PRODUCTION_SECRET_LENGTH = 32


def _parse_csv_env(name: str, default: str) -> list[str]:
    """Tách biến môi trường dạng danh sách phân cách bởi dấu phẩy."""
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


def build_database_url() -> str:
    """Tạo chuỗi kết nối PostgreSQL từ DATABASE_URL hoặc các biến POSTGRES_*.

    Nếu có `DATABASE_URL` thì ưu tiên dùng trực tiếp (hữu ích khi chạy trên CI hoặc deploy);
    nếu không có thì ghép từ `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`,
    `POSTGRES_PORT`, `POSTGRES_DB`.
    Hàm `quote_plus` giúp tránh lỗi khi mật khẩu chứa ký tự đặc biệt.
    """
    explicit_url = os.getenv("DATABASE_URL", "").strip()
    if explicit_url:
        # Chuyển scheme cũ sang psycopg v3 để tương thích driver đã khai báo.
        if explicit_url.startswith("postgres://"):
            return explicit_url.replace("postgres://", "postgresql+psycopg://", 1)
        if explicit_url.startswith("postgresql://"):
            return explicit_url.replace("postgresql://", "postgresql+psycopg://", 1)
        return explicit_url

    user = quote_plus(os.getenv("POSTGRES_USER", "slearning_user"))
    password = quote_plus(os.getenv("POSTGRES_PASSWORD", ""))
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")
    db_name = os.getenv("POSTGRES_DB", "slearning_db")

    # Không nhúng mật khẩu cứng trong mã nguồn; yêu cầu cung cấp qua biến môi trường.
    credentials = f"{user}:{password}" if password else user
    return f"postgresql+psycopg://{credentials}@{host}:{port}/{db_name}"


class BaseConfig:
    """Cấu hình dùng chung cho mọi môi trường."""

    APP_NAME = "slearning-web-api"
    APP_VERSION = "0.1.0"
    ENV_NAME = "base"

    SECRET_KEY: str = ""
    JWT_SECRET_KEY: str = ""
    JWT_EXPIRES_HOURS: int = 24
    SQLALCHEMY_DATABASE_URI: str = ""
    SQLALCHEMY_ECHO: bool = False
    CORS_ORIGINS: list[str] = []

    DEBUG: bool = False
    TESTING: bool = False

    def __init__(self) -> None:
        # Đọc biến môi trường khi khởi tạo instance để đảm bảo luôn nhận giá trị từ .env.
        self.SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
        self.JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-jwt-only-change-me")
        self.JWT_EXPIRES_HOURS = int(os.getenv("JWT_EXPIRES_HOURS", "24"))
        self.CORS_ORIGINS = _parse_csv_env(
            "CORS_ORIGINS",
            "http://localhost:5500,http://127.0.0.1:5500,http://localhost:8000,http://127.0.0.1:8000",
        )

    @classmethod
    def validate_runtime_config(cls, config: Mapping[str, Any]) -> None:
        """Hook kiểm tra cấu hình bắt buộc theo từng môi trường."""
        _ = config


class DevelopmentConfig(BaseConfig):
    """Cấu hình cho môi trường phát triển trên máy cá nhân."""

    ENV_NAME = "development"

    def __init__(self) -> None:
        super().__init__()
        self.DEBUG = os.getenv("FLASK_DEBUG", "true").lower() == "true"
        self.SQLALCHEMY_DATABASE_URI = build_database_url()


class TestingConfig(BaseConfig):
    """Cấu hình cho kiểm thử tự động pytest (dùng SQLite in-memory)."""

    ENV_NAME = "testing"
    TESTING = True
    DEBUG = False

    def __init__(self) -> None:
        super().__init__()
        self.SECRET_KEY = "test-secret-key"
        # Đủ 32 byte để PyJWT (HS256) không cảnh báo InsecureKeyLengthWarning khi chạy test.
        self.JWT_SECRET_KEY = "test-jwt-secret-key-at-least-32-bytes"
        self.SQLALCHEMY_DATABASE_URI = os.getenv("TEST_DATABASE_URL", "sqlite:///:memory:")


def _is_weak_secret(value: str) -> bool:
    """Kiểm tra khóa bí mật rỗng, quá ngắn hoặc nằm trong danh sách giá trị mẫu yếu."""
    stripped = value.strip()
    return (
        len(stripped) < _MIN_PRODUCTION_SECRET_LENGTH
        or stripped.lower() in _WEAK_SECRET_VALUES
    )


class ProductionConfig(BaseConfig):
    """Cấu hình cho môi trường triển khai thực tế."""

    ENV_NAME = "production"
    DEBUG = False

    def __init__(self) -> None:
        super().__init__()
        self.SECRET_KEY = os.getenv("SECRET_KEY", "")
        self.JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "")
        self.SQLALCHEMY_DATABASE_URI = build_database_url()

    @classmethod
    def validate_runtime_config(cls, config: Mapping[str, Any]) -> None:
        """Bắt buộc khai báo bí mật mạnh và cấu hình database rõ ràng ở production."""
        issues: list[str] = []
        secret_key = str(config.get("SECRET_KEY", ""))
        jwt_secret_key = str(config.get("JWT_SECRET_KEY", ""))

        if _is_weak_secret(secret_key):
            issues.append("SECRET_KEY (trống, giá trị mẫu hoặc ngắn hơn 32 ký tự)")
        if _is_weak_secret(jwt_secret_key):
            issues.append("JWT_SECRET_KEY (trống, giá trị mẫu hoặc ngắn hơn 32 ký tự)")
        has_db_url = bool(os.getenv("DATABASE_URL", "").strip())
        has_db_password = bool(os.getenv("POSTGRES_PASSWORD", "").strip())
        if not has_db_url and not has_db_password:
            issues.append("DATABASE_URL hoặc POSTGRES_PASSWORD")
        if bool(config.get("DEBUG", False)):
            issues.append("DEBUG phải là False")

        if issues:
            raise RuntimeError(
                f"Cấu hình production không an toàn hoặc còn thiếu: {', '.join(issues)}"
            )


def get_config_class(env_name: str) -> BaseConfig:
    """Chọn đối tượng cấu hình phù hợp dựa trên tên môi trường."""
    normalized = env_name.strip().lower()
    if normalized == "testing":
        return TestingConfig()
    if normalized == "production":
        return ProductionConfig()
    return DevelopmentConfig()
