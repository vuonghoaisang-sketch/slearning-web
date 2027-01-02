"""Khởi tạo và quản lý kết nối SQLAlchemy cho Backend Slearning Web.

File này tách riêng phần tạo Engine và Session khỏi `app/__init__.py` để:
- Các model trong `app/models/` cùng kế thừa `Base` mà không gây vòng lặp import.
- Các route và test dùng chung một nguồn quản lý kết nối database duy nhất.
"""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from flask import Flask, current_app
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    """Lớp cơ sở cho toàn bộ model SQLAlchemy trong hệ thống."""


def _create_db_engine(database_url: str, *, echo: bool = False) -> Engine:
    """Tạo SQLAlchemy Engine phù hợp cho PostgreSQL hoặc SQLite test."""
    if database_url.startswith("sqlite"):
        engine_kwargs: dict[str, Any] = {
            "echo": echo,
            "connect_args": {"check_same_thread": False},
        }
        # StaticPool giúp SQLite :memory: dùng chung dữ liệu giữa các session trong test.
        if database_url in {"sqlite:///:memory:", "sqlite://"}:
            engine_kwargs["poolclass"] = StaticPool
        return create_engine(database_url, **engine_kwargs)

    return create_engine(
        database_url,
        echo=echo,
        # Tự kiểm tra kết nối còn sống trước khi lấy từ pool (tránh lỗi sau khi DB khởi động lại).
        pool_pre_ping=True,
        connect_args={"connect_timeout": 10},
    )


def init_db(app: Flask) -> None:
    """Gắn SQLAlchemy Engine và Session factory vào đối tượng Flask app."""
    database_url: str = app.config.get("SQLALCHEMY_DATABASE_URI", "")
    echo: bool = bool(app.config.get("SQLALCHEMY_ECHO", False))

    engine = _create_db_engine(database_url, echo=echo)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    app.extensions["db_engine"] = engine
    app.extensions["db_session_factory"] = session_factory


def get_engine(app: Flask | None = None) -> Engine:
    """Lấy SQLAlchemy Engine từ app hiện tại."""
    target_app = app or current_app
    engine: Engine = target_app.extensions["db_engine"]
    return engine


def get_db_session() -> Generator[Session, None, None]:
    """Cung cấp SQLAlchemy Session cho một thao tác và tự động đóng sau khi xong."""
    session_factory: sessionmaker[Session] = current_app.extensions["db_session_factory"]
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


def check_db_connection(app: Flask | None = None) -> tuple[bool, str]:
    """Kiểm tra kết nối database bằng truy vấn nhẹ SELECT 1."""
    target_app = app or current_app
    try:
        engine = get_engine(target_app)
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True, "connected"
    except SQLAlchemyError:
        # Không trả thông báo lỗi chi tiết để tránh lộ host, user hoặc chuỗi kết nối.
        return False, "disconnected"
