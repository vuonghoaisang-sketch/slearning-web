"""Tạo bảng cart_items để lưu giỏ hàng khóa học thực tế trong PostgreSQL.

Revision ID: 0003_add_cart_items
Revises: 0002_add_username_to_users
Create Date: 2027-01-01
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_add_cart_items"
down_revision: str | Sequence[str] | None = "0002_add_username_to_users"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Tạo bảng cart_items mới mà không ảnh hưởng dữ liệu 5 bảng hiện có."""
    op.create_table(
        "cart_items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column(
            "added_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "course_id", name="uq_cart_items_user_course"),
    )
    op.create_index("ix_cart_items_course_id", "cart_items", ["course_id"], unique=False)
    op.create_index("ix_cart_items_user_id", "cart_items", ["user_id"], unique=False)


def downgrade() -> None:
    """Hoàn tác bằng cách xóa index và bảng cart_items."""
    op.drop_index("ix_cart_items_user_id", table_name="cart_items")
    op.drop_index("ix_cart_items_course_id", table_name="cart_items")
    op.drop_table("cart_items")
