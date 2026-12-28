"""Thêm cột username (duy nhất, bắt buộc) vào bảng users.

Revision ID: 0002_add_username_to_users
Revises: 0001_initial_schema
Create Date: 2026-12-24
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_add_username_to_users"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Bổ sung cột username mà không làm mất dữ liệu bảng users hiện có."""
    # Thêm cột cho phép NULL trước để tránh lỗi nếu bảng đã có bản ghi cũ.
    op.add_column("users", sa.Column("username", sa.String(length=50), nullable=True))
    op.execute(sa.text("UPDATE users SET username = 'user_' || id WHERE username IS NULL"))
    op.alter_column("users", "username", existing_type=sa.String(length=50), nullable=False)
    op.create_index("ix_users_username", "users", ["username"], unique=True)


def downgrade() -> None:
    """Hoàn tác bằng cách xóa chỉ mục và cột username."""
    op.drop_index("ix_users_username", table_name="users")
    op.drop_column("users", "username")
