"""Cấu hình môi trường chạy migration cho Alembic.

Dữ liệu đi theo luồng:
`.env` -> `build_database_url()` -> `config.set_main_option("sqlalchemy.url", ...)` -> PostgreSQL.
Alembic so sánh `Base.metadata` (từ `app.models`) với database thật để áp dụng hoặc tạo migration.
"""

from __future__ import annotations

from logging.config import fileConfig
from pathlib import Path

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import engine_from_config, pool

# Nạp .env ở thư mục gốc repository nếu tồn tại (không ghi đè biến môi trường hệ thống).
root_env_path = Path(__file__).resolve().parents[2] / ".env"
if root_env_path.exists():
    load_dotenv(root_env_path, override=False)

from app.config import build_database_url  # noqa: E402
from app.models import Base  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Nạp URL database từ biến môi trường thay vì lưu cứng trong alembic.ini.
# Thay `%` thành `%%` vì ConfigParser của Python coi dấu `%` đơn là ký tự nội suy biến.
database_url = config.get_main_option("sqlalchemy.url") or build_database_url()
config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Chạy migration ở chế độ offline (xuất câu lệnh SQL mà không cần kết nối DB)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Chạy migration trực tiếp trên database đang hoạt động."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
