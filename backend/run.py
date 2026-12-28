"""Điểm khởi chạy máy chủ phát triển cho Backend Flask Slearning Web."""

from __future__ import annotations

import os

from app import create_app

app = create_app()


if __name__ == "__main__":
    host = os.getenv("FLASK_HOST", "127.0.0.1")
    port = int(os.getenv("FLASK_PORT", "5000"))
    debug = bool(app.config.get("DEBUG", False))
    # Không bật debug=True trên môi trường production (được điều khiển bởi FLASK_ENV/FLASK_DEBUG).
    app.run(host=host, port=port, debug=debug)
