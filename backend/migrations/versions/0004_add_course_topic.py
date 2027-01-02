"""Thêm cột topic vào bảng courses để hỗ trợ lọc khóa học theo chủ đề.

Revision ID: 0004_add_course_topic
Revises: 0003_add_cart_items
Create Date: 2027-01-01
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_add_course_topic"
down_revision: str | Sequence[str] | None = "0003_add_cart_items"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Thêm cột topic (nullable) và index cho bảng courses mà không ảnh hưởng dữ liệu cũ."""
    op.add_column("courses", sa.Column("topic", sa.String(length=50), nullable=True))
    op.create_index("ix_courses_topic", "courses", ["topic"], unique=False)


def downgrade() -> None:
    """Hoàn tác bằng cách xóa index và cột topic."""
    op.drop_index("ix_courses_topic", table_name="courses")
    op.drop_column("courses", "topic")
