# Slearning Web

Nền tảng học trực tuyến **Slearning** gồm hai repository riêng biệt (`slearning-web` và `slearning-android`). Repository này chứa **Website** (HTML5, CSS3, Vanilla JavaScript) và **Backend REST API dùng chung** (Flask + SQLAlchemy + Alembic + PostgreSQL).

Cả Website và ứng dụng Android (Flutter) đều kết nối tới **một Backend Flask REST API duy nhất** và dùng chung một cơ sở dữ liệu PostgreSQL thông qua Backend.

## Trạng thái hiện tại

**Đã hoàn thành (Backend REST API, Frontend Web & nền tảng):**
- Cấu trúc dự án, Application Factory Flask, cấu hình theo môi trường (`development`, `testing`, `production`), Docker Compose cho PostgreSQL 16 và `Dockerfile` (non-root).
- Lược đồ 5 bảng MVP (`users`, `courses`, `lessons`, `enrollments`, `lesson_progress`) quản lý duy nhất qua Alembic (`0001_initial_schema`, `0002_add_username_to_users`).
- Kiểm tra tình trạng hệ thống: `GET /api/health`.
- Xác thực tài khoản và phân quyền cơ bản:
  - Đăng ký: `POST /api/auth/register` (băm mật khẩu bằng `bcrypt`, mặc định `role = USER`).
  - Đăng nhập: `POST /api/auth/login` (cấp JWT `HS256` có thời hạn `JWT_EXPIRES_HOURS`).
  - Thông tin tài khoản hiện tại: `GET /api/auth/me` (xác thực Bearer JWT và truy vấn lại DB).
  - Kiểm tra phân quyền tái sử dụng: `@login_required`, `@roles_required`, `@admin_required`.
- Khóa học công khai:
  - Danh sách khóa học (`PUBLISHED`, tìm kiếm, phân trang): `GET /api/courses`.
  - Chi tiết khóa học kèm metadata bài học: `GET /api/courses/<id>` (không lộ `content` và `video_url`).
- Đăng ký khóa học (giả lập, không thanh toán thật):
  - Đăng ký khóa học cho `USER`: `POST /api/courses/<id>/enroll`.
  - Khóa học của tôi: `GET /api/my-courses`.
- Học bài và tiến độ học tập (`USER` đã đăng ký khóa học):
  - Xem nội dung bài học kèm trạng thái hoàn thành (`is_completed`, `completed_at`): `GET /api/lessons/<id>`.
  - Đánh dấu hoàn thành bài học (idempotent): `POST /api/lessons/<id>/complete`.
- Quản trị khóa học (`ADMIN`):
  - Danh sách tất cả khóa học (`DRAFT`, `PUBLISHED`, `ARCHIVED`, phân trang): `GET /api/admin/courses`.
  - Tạo khóa học mới (mặc định `DRAFT`): `POST /api/admin/courses`.
  - Cập nhật từng phần thông tin/trạng thái khóa học: `PUT /api/admin/courses/<id>`.
  - Lưu trữ mềm khóa học (`ARCHIVED`, giữ nguyên dữ liệu liên quan): `DELETE /api/admin/courses/<id>`.
- Giao diện Website (HTML5/CSS3/Vanilla JS):
  - Danh sách khóa học (`frontend/index.html`): tìm kiếm theo tên, phân trang, trạng thái loading/rỗng/lỗi.
  - Chi tiết khóa học (`frontend/pages/course-detail.html?id=<id>`): hiển thị metadata bài học, đăng ký khóa học và mở bài học khi `USER` đã đăng ký.
  - Đăng ký & đăng nhập (`frontend/pages/register.html`, `frontend/pages/login.html`): duy trì phiên bằng JWT, phân biệt `USER`/`ADMIN` trên header.
  - Khóa học của tôi (`frontend/pages/my-courses.html`).
  - Trang học bài (`frontend/pages/lesson.html?id=<id>`): hiển thị nội dung, video an toàn, đánh dấu hoàn thành, chống stale request khi đăng xuất/đổi tài khoản.
  - Trang quản lý khóa học cho `ADMIN` (`frontend/pages/admin-courses.html`).
- Bộ kiểm thử tự động `pytest` (137 test, coverage 96%), cấu hình `Ruff`, `mypy` và workflow GitHub Actions (`.github/workflows/ci.yml`).

**Chưa triển khai:**
- Quản lý bài học (`lessons` CRUD) trên giao diện và API `ADMIN`.
- Cơ chế thu hồi JWT phía server (JWT blacklist) khi đăng xuất; hiện phía client chỉ xóa token đã lưu.
- Tích hợp ứng dụng di động `slearning-android` (repository riêng).

## Công nghệ sử dụng

- **Frontend:** HTML5, CSS3, Vanilla JavaScript
- **Backend:** Python 3.11+, Flask, SQLAlchemy 2.x, Alembic
- **Database:** PostgreSQL 16 (qua Docker Compose)
- **Bảo mật:** JWT (`PyJWT`), `bcrypt`, kiểm tra dữ liệu đầu vào, biến môi trường `.env`
- **Kiểm thử & chất lượng mã:** `pytest`, `pytest-cov`, `Ruff`, `mypy`
- **CI/CD:** GitHub Actions

## Cấu trúc thư mục

```text
slearning-web/
├── frontend/
│   ├── assets/
│   │   ├── css/styles.css
│   │   ├── js/
│   │   │   ├── admin-courses.js
│   │   │   ├── auth.js
│   │   │   ├── course-detail.js
│   │   │   ├── courses.js
│   │   │   ├── lesson.js
│   │   │   ├── main.js
│   │   │   └── my-courses.js
│   │   └── images/.gitkeep
│   ├── pages/
│   │   ├── .gitkeep
│   │   ├── admin-courses.html
│   │   ├── course-detail.html
│   │   ├── lesson.html
│   │   ├── login.html
│   │   ├── my-courses.html
│   │   └── register.html
│   └── index.html
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── extensions.py
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   ├── course.py
│   │   │   ├── enrollment.py
│   │   │   ├── lesson.py
│   │   │   ├── lesson_progress.py
│   │   │   └── user.py
│   │   ├── routes/
│   │   │   ├── __init__.py
│   │   │   ├── admin_courses.py
│   │   │   ├── auth.py
│   │   │   ├── courses.py
│   │   │   ├── enrollments.py
│   │   │   ├── health.py
│   │   │   └── lessons.py
│   │   ├── services/
│   │   │   └── __init__.py
│   │   └── utils/
│   │       ├── __init__.py
│   │       └── auth.py
│   ├── migrations/
│   │   ├── versions/
│   │   │   ├── 0001_initial_schema.py
│   │   │   └── 0002_add_username_to_users.py
│   │   ├── alembic.ini
│   │   ├── env.py
│   │   └── script.py.mako
│   ├── tests/
│   │   ├── __init__.py
│   │   ├── conftest.py
│   │   ├── test_admin_courses.py
│   │   ├── test_auth.py
│   │   ├── test_auth_middleware.py
│   │   ├── test_courses.py
│   │   ├── test_enrollments.py
│   │   ├── test_health.py
│   │   └── test_lessons.py
│   ├── pyproject.toml
│   ├── requirements.txt
│   └── run.py
├── database/
│   └── init.sql             # Tài liệu SQL tham khảo (không tự động chạy)
├── docs/
│   ├── PROJECT_SPEC.md
│   └── API_DOCUMENTATION.md
├── .github/workflows/ci.yml
├── .dockerignore
├── .env.example
├── .gitignore
├── CONTRIBUTING.md
├── docker-compose.yml
├── Dockerfile
├── LICENSE
├── README.md
└── SECURITY.md
```

## 1. Yêu cầu môi trường

- **Python:** 3.11 trở lên (đã kiểm tra trên Python 3.11 trong Docker và Python 3.13 trên máy Windows)
- **Docker Desktop:** có hỗ trợ Docker Compose v2 (`docker compose`)
- **Git** và trình duyệt web hiện đại

## 2. Cấu hình biến môi trường

Sao chép `.env.example` thành `.env` tại thư mục gốc dự án và tự đặt mật khẩu/khóa bí mật cho máy cục bộ:

```powershell
Copy-Item .env.example .env
```

Gợi ý tạo chuỗi bí mật ngẫu nhiên cho `SECRET_KEY`, `JWT_SECRET_KEY` và `POSTGRES_PASSWORD`:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

### Ý nghĩa các biến môi trường quan trọng

| Biến | Ý nghĩa | Ghi chú |
| --- | --- | --- |
| `FLASK_ENV` | Môi trường chạy (`development`, `testing`, `production`) | Production sẽ từ chối secret yếu hoặc `DEBUG=true` |
| `FLASK_DEBUG` | Bật/tắt chế độ debug của Flask (`true` / `false`) | Chỉ bật khi phát triển trên máy cá nhân |
| `FLASK_HOST`, `FLASK_PORT` | Địa chỉ và cổng lắng nghe của Backend | Mặc định `127.0.0.1:5000` |
| `SECRET_KEY` | Khóa bí mật của Flask | Nên dài tối thiểu 32 ký tự |
| `JWT_SECRET_KEY` | Khóa ký token JWT | Nên khác `SECRET_KEY` và dài tối thiểu 32 ký tự |
| `JWT_EXPIRES_HOURS` | Thời hạn hiệu lực của JWT (theo giờ) | Mặc định `24` |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Tên DB, tài khoản và mật khẩu PostgreSQL | Phải khớp giữa Docker Compose và Backend |
| `POSTGRES_HOST`, `POSTGRES_PORT` | Địa chỉ và cổng PostgreSQL | Mặc định `127.0.0.1:5432` khi chạy trên máy host |
| `DATABASE_URL` | Tùy chọn: ghi đè toàn bộ chuỗi kết nối DB | Nếu đặt, ưu tiên hơn các biến `POSTGRES_*` |
| `CORS_ORIGINS` | Danh sách origin Frontend được phép gọi API | Phân cách bằng dấu phẩy |

Không commit file `.env` lên Git.

## 3. Khởi chạy PostgreSQL bằng Docker Compose

Yêu cầu đã cài đặt và mở Docker Desktop:

```powershell
docker compose up -d --wait postgres
docker compose ps
```

Để dừng PostgreSQL (giữ nguyên dữ liệu trong volume):

```powershell
docker compose down
```

Lưu ý:
- Không dùng `docker compose down -v` nếu không muốn xóa dữ liệu database.
- Nếu đổi `POSTGRES_PASSWORD` trong `.env` sau khi volume đã khởi tạo, cần đổi mật khẩu tài khoản database tương ứng bằng `ALTER USER` để hai bên luôn đồng bộ.
- Schema cơ sở dữ liệu được quản lý **duy nhất bằng Alembic**. Docker Compose chỉ khởi chạy PostgreSQL trống; file `database/init.sql` chỉ giữ lại để tham khảo và không tự động chạy.

## 4. Cài đặt Backend, chạy migration và khởi động server

Tạo và kích hoạt môi trường ảo, cài thư viện:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Chạy migration Alembic để tạo đủ 5 bảng MVP (bắt buộc khi khởi tạo database mới):

```powershell
alembic -c migrations/alembic.ini upgrade head
alembic -c migrations/alembic.ini current
```

Khởi động Flask Backend:

```powershell
python run.py
```

Kiểm tra kết nối API:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/health
```

## 5. Chạy Frontend trên máy tính

Mở một cửa sổ terminal khác tại thư mục gốc dự án và phục vụ thư mục `frontend` bằng HTTP server tĩnh của Python:

```powershell
python -m http.server 5500 --directory frontend
```

Sau đó truy cập `http://localhost:5500` trên trình duyệt để xem danh sách khóa học (tự gọi `GET /api/courses`), tìm kiếm, phân trang và mở trang chi tiết (`./pages/course-detail.html?id=<id>`, gọi `GET /api/courses/<id>`).

### Cấu hình địa chỉ Backend API (tùy chọn)

Mặc định Frontend gọi `http://127.0.0.1:5000`. Nếu Backend chạy ở địa chỉ/cổng khác, khai báo biến `window.SLEARNING_API_BASE_URL` trước thẻ `<script src="...main.js">`, đồng thời thêm origin Frontend vào `CORS_ORIGINS` trong `.env`.

### Kiểm tra kết nối giữa Frontend và Backend

1. Xác nhận Backend trả `200`: `Invoke-RestMethod http://127.0.0.1:5000/api/health`.
2. Xác nhận API danh sách khóa học trả `200`: `Invoke-RestMethod http://127.0.0.1:5000/api/courses`.
3. Mở `http://localhost:5500` và kiểm tra DevTools → Network không bị lỗi CORS hay `Failed to fetch`.

### Chuẩn bị tài khoản USER và ADMIN để kiểm thử

- **Tài khoản `USER`:** mở `http://localhost:5500/pages/register.html` (hoặc gọi `POST /api/auth/register`). Mọi tài khoản đăng ký công khai luôn mặc định có `role = USER`.
- **Tài khoản `ADMIN`:** hệ thống **không** cho đăng ký `ADMIN` qua API công khai và **không** tạo sẵn mật khẩu mặc định. Để kiểm thử cục bộ, hãy đăng ký một tài khoản bình thường trước rồi nâng quyền trực tiếp trong PostgreSQL (hoặc chèn trực tiếp bằng `bcrypt` hash):

```powershell
docker exec -it slearning-postgres psql -U slearning_user -d slearning_db -c "UPDATE users SET role = 'ADMIN' WHERE email = 'your-admin@example.com';"
```

## 6. Kiểm thử và kiểm tra chất lượng mã

Trong thư mục `backend` (đã kích hoạt môi trường ảo `.venv`):

```powershell
pytest
pytest --cov=app --cov-report=term-missing
ruff check .
mypy app
```

Kiểm tra cú pháp JavaScript từ thư mục gốc dự án (yêu cầu Node.js):

```powershell
node --check frontend\assets\js\main.js
node --check frontend\assets\js\courses.js
node --check frontend\assets\js\course-detail.js
node --check frontend\assets\js\auth.js
node --check frontend\assets\js\my-courses.js
node --check frontend\assets\js\lesson.js
node --check frontend\assets\js\admin-courses.js
```

## Tài liệu liên quan

- [Đặc tả dự án](docs/PROJECT_SPEC.md)
- [Tài liệu API](docs/API_DOCUMENTATION.md)
- [Chính sách bảo mật](SECURITY.md)
- [Hướng dẫn đóng góp](CONTRIBUTING.md)
- [Giấy phép (MIT License)](LICENSE)
