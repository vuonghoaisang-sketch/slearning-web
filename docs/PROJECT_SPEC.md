# Đặc tả dự án Slearning Web

## 1. Bối cảnh và kiến trúc tổng thể

Hệ thống học trực tuyến **Slearning** gồm hai repository tách biệt:

- `slearning-web`: Giao diện Website (HTML5, CSS3, Vanilla JS) và **Backend REST API dùng chung** (Flask + PostgreSQL).
- `slearning-android`: Ứng dụng di động viết bằng Flutter ở repository riêng.

Cả Website và Android đều giao tiếp với **một Backend Flask REST API duy nhất** và truy cập cùng **một cơ sở dữ liệu PostgreSQL** thông qua Backend. Không xây dựng Backend thứ hai cho Android.

```mermaid
flowchart LR
    Web["Website (HTML/CSS/JS)"] --> API["Backend Flask REST API"]
    Android["Android App (Flutter)"] --> API
    API --> DB[("PostgreSQL")]
```

## 2. Công nghệ sử dụng

- **Frontend:** HTML5, CSS3, Vanilla JavaScript.
- **Backend:** Python 3.11+, Flask, SQLAlchemy 2.x, Alembic.
- **Database:** PostgreSQL 16 (khởi chạy cục bộ bằng Docker Compose).
- **Bảo mật:** JWT (`PyJWT`), `bcrypt`, kiểm tra dữ liệu đầu vào, quản lý bí mật qua biến môi trường.
- **Chất lượng mã nguồn:** `pytest`, `pytest-cov`, `Ruff`, `mypy`.
- **CI/CD:** GitHub Actions.

## 3. Lược đồ cơ sở dữ liệu MVP (5 bảng chính)

```mermaid
erDiagram
    users ||--o{ enrollments : registers
    courses ||--o{ enrollments : has
    courses ||--o{ lessons : contains
    users ||--o{ lesson_progress : tracks
    lessons ||--o{ lesson_progress : measured_by

    users {
        int id PK
        varchar username UK
        varchar full_name
        varchar email UK
        varchar password_hash
        varchar role "USER | ADMIN"
        timestamptz created_at
    }

    courses {
        int id PK
        varchar title
        text description
        varchar thumbnail
        numeric price
        varchar status "DRAFT | PUBLISHED | ARCHIVED"
        timestamptz created_at
    }

    lessons {
        int id PK
        int course_id FK
        varchar title
        text content
        varchar video_url "Chỉ lưu URL"
        int position
    }

    enrollments {
        int id PK
        int user_id FK
        int course_id FK
        timestamptz enrolled_at
    }

    lesson_progress {
        int id PK
        int user_id FK
        int lesson_id FK
        boolean is_completed
        timestamptz completed_at
    }
```

### Quy tắc toàn vẹn dữ liệu

- `username` và `email` trong bảng `users` là duy nhất (`UNIQUE`).
- Một người dùng chỉ đăng ký cùng một khóa học một lần (`UNIQUE(user_id, course_id)`).
- Một người dùng chỉ có một bản ghi tiến độ cho mỗi bài học (`UNIQUE(user_id, lesson_id)`).
- Thứ tự bài học không trùng nhau trong cùng một khóa học (`UNIQUE(course_id, position)`).
- Không tạo bảng `purchases` trùng lặp với `enrollments`.
- Không lưu file video nhị phân trong database; chỉ lưu URL ở `lessons.video_url`.
- Khóa ngoại từ `enrollments` tới `users` và `courses` dùng `ON DELETE RESTRICT` để bảo toàn lịch sử đăng ký; khi cần ngừng bán khóa học, ưu tiên chuyển `status` sang `ARCHIVED`.

## 4. Phạm vi chức năng MVP

### Người học (`USER`)

- Đăng ký và đăng nhập — **Đã hoàn thành (Backend API & Frontend)**.
- Xem thông tin tài khoản hiện tại (`GET /api/auth/me`) — **Đã hoàn thành (Backend API & Frontend)**.
- Xem danh sách khóa học — **Đã hoàn thành (Backend API & Frontend)**.
- Xem chi tiết khóa học (metadata bài học) — **Đã hoàn thành (Backend API & Frontend)**.
- Đăng ký khóa học (giả lập, không thanh toán thật) — **Đã hoàn thành (Backend API & Frontend)**.
- Xem các khóa học của tôi (`GET /api/my-courses`) — **Đã hoàn thành (Backend API & Frontend)**.
- Xem nội dung bài học (`content`, `video_url`) — **Đã hoàn thành (Backend API & Frontend)**.
- Đánh dấu bài học đã hoàn thành — **Đã hoàn thành (Backend API & Frontend)**.

### Quản trị viên (`ADMIN`)

- Đăng nhập và xác thực quyền `ADMIN` — **Đã hoàn thành (Backend API & Frontend)**.
- Xem danh sách tất cả khóa học (`DRAFT`, `PUBLISHED`, `ARCHIVED`) — **Đã hoàn thành (Backend API & Frontend)**.
- Thêm khóa học — **Đã hoàn thành (Backend API & Frontend)**.
- Chỉnh sửa khóa học (bao gồm trạng thái) — **Đã hoàn thành (Backend API & Frontend)**.
- Ẩn/lưu trữ khóa học (`ARCHIVED`, bảo toàn dữ liệu) — **Đã hoàn thành (Backend API & Frontend)**.
- Quản lý bài học (`lessons` CRUD) — **Chưa triển khai**.

### Ngoài phạm vi MVP

Không triển khai giỏ hàng, thanh toán thật, chat, diễn đàn hoặc Microservices.

## 5. Lộ trình triển khai

1. **Giai đoạn 1 (Đã hoàn thành):** Thiết lập nền tảng thư mục, Flask Backend, cấu hình PostgreSQL/Docker Compose, 5 model MVP + migration Alembic, endpoint `GET /api/health`, pytest và cấu hình CI.
2. **Giai đoạn 2 (Đã hoàn thành):** Đăng ký, đăng nhập, băm mật khẩu bằng `bcrypt`, xác thực JWT (`GET /api/auth/me`) và phân quyền `USER`/`ADMIN`.
3. **Giai đoạn 3 (Đã hoàn thành):** API công khai khóa học, đăng ký khóa học, khóa học của tôi, nội dung bài học, đánh dấu hoàn thành kèm trạng thái tiến độ và CRUD/list/archive khóa học cho `ADMIN`.
4. **Giai đoạn 4 (Đã hoàn thành):** Giao diện Website cho người học và quản trị viên (`index.html`, `course-detail.html`, `register.html`, `login.html`, `my-courses.html`, `lesson.html`, `admin-courses.html`).
5. **Giai đoạn 5 (Đang hoàn thiện):** Đã hoàn thành kiểm thử tích hợp với PostgreSQL thật qua Docker và kiểm thử luồng giao diện trên trình duyệt (Task 08.6); tiếp theo là phối hợp tích hợp với `slearning-android`.
