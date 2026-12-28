"""Cấu hình fixture dùng chung cho các bài kiểm thử pytest."""

from __future__ import annotations

from collections.abc import Generator

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app import create_app
from app.extensions import get_engine
from app.models import Base


@pytest.fixture()
def app() -> Generator[Flask, None, None]:
    """Tạo Flask app cấu hình testing với SQLite in-memory riêng cho từng test."""
    test_app = create_app("testing")
    engine = get_engine(test_app)
    Base.metadata.create_all(engine)
    yield test_app
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture()
def client(app: Flask) -> FlaskClient:
    """Trả về test client để gửi HTTP request giả lập tới Flask app."""
    return app.test_client()
