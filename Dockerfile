# Dockerfile tối giản cho Backend Flask Slearning Web.
# Môi trường production nên chạy qua WSGI server (ví dụ Gunicorn) thay vì Flask dev server.

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_DEBUG=false \
    FLASK_HOST=0.0.0.0 \
    FLASK_PORT=5000

WORKDIR /app

# Cài đặt dependencies trước để tận dụng Docker layer cache.
COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# Sao chép mã nguồn Backend.
COPY backend/ /app/

# Chạy ứng dụng bằng user không có quyền root.
RUN useradd --create-home appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 5000

CMD ["python", "run.py"]
