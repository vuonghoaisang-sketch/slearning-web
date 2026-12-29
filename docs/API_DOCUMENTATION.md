# Tài liệu REST API - Slearning Web

Base URL (môi trường phát triển): `http://127.0.0.1:5000`

Tất cả endpoint API đều dùng tiền tố `/api` và trả về JSON với mã hóa UTF-8.

## 1. Endpoint đã triển khai

### Kiểm tra tình trạng hệ thống

- **Method & Path:** `GET /api/health`
- **Xác thực:** Không yêu cầu.
- **Mục đích:** Xác nhận Backend đang chạy và kiểm tra kết nối tới cơ sở dữ liệu bằng truy vấn nhẹ `SELECT 1`.

**Ví dụ phản hồi khi DB đã kết nối (`200 OK`):**

```json
{
  "status": "ok",
  "service": "slearning-web-api",
  "version": "0.1.0",
  "environment": "development",
  "database": "connected"
}
```

**Ví dụ phản hồi khi DB chưa sẵn sàng (`200 OK`):**

```json
{
  "status": "ok",
  "service": "slearning-web-api",
  "version": "0.1.0",
  "environment": "development",
  "database": "disconnected",
  "database_message": "Không thể kết nối cơ sở dữ liệu."
}
```

### Đăng ký tài khoản

- **Method & Path:** `POST /api/auth/register`
- **Xác thực:** Không yêu cầu.
- **Mục đích:** Tạo tài khoản người học mới (`role` luôn mặc định là `USER`). Mật khẩu được băm bằng `bcrypt` trước khi lưu vào bảng `users`.

**Request body:**

```json
{
  "username": "sinhvien01",
  "email": "sinhvien01@example.com",
  "password": "matkhau-toi-thieu-8-ky-tu"
}
```

**Phản hồi thành công (`201 Created`):**

```json
{
  "message": "Đăng ký tài khoản thành công.",
  "user": {
    "id": 1,
    "username": "sinhvien01",
    "email": "sinhvien01@example.com",
    "role": "USER"
  }
}
```

**Lỗi thường gặp:** `400` (thiếu trường, sai định dạng email, mật khẩu < 8 ký tự, username ngoài khoảng 3–50 ký tự), `409` (email hoặc username đã tồn tại).

### Đăng nhập

- **Method & Path:** `POST /api/auth/login`
- **Xác thực:** Không yêu cầu.
- **Mục đích:** Xác thực tài khoản bằng `bcrypt` và cấp JWT (chuẩn `HS256`, có thời hạn `JWT_EXPIRES_HOURS`).

**Request body:**

```json
{
  "email": "sinhvien01@example.com",
  "password": "matkhau-toi-thieu-8-ky-tu"
}
```

**Phản hồi thành công (`200 OK`):**

```json
{
  "message": "Đăng nhập thành công.",
  "access_token": "<jwt-token>",
  "token_type": "Bearer",
  "user": {
    "id": 1,
    "username": "sinhvien01",
    "email": "sinhvien01@example.com",
    "role": "USER"
  }
}
```

**Lỗi thường gặp:** `400` (thiếu `email` hoặc `password`), `401` (`"Email hoặc mật khẩu không chính xác."`).

### Lấy thông tin tài khoản hiện tại

- **Method & Path:** `GET /api/auth/me`
- **Xác thực:** Bắt buộc gửi header `Authorization: Bearer <access_token>`.
- **Mục đích:** Xác nhận JWT hợp lệ, kiểm tra tài khoản còn tồn tại trong database và trả thông tin cơ bản (không bao giờ trả `password_hash`).

**Phản hồi thành công (`200 OK`):**

```json
{
  "user": {
    "id": 1,
    "username": "sinhvien01",
    "email": "sinhvien01@example.com",
    "role": "USER"
  }
}
```

**Lỗi thường gặp:** `401` (thiếu token, sai định dạng header, token sai chữ ký/thuật toán, token hết hạn, hoặc tài khoản không còn tồn tại).

### Ghi chú về đăng xuất và phân quyền

- **Đăng xuất (Logout):** Hệ thống chưa xây dựng JWT blacklist hay cơ chế thu hồi token phía server. Khi người dùng đăng xuất, ứng dụng Website hoặc Flutter chỉ cần **xóa token đã lưu** ở phía client; token cũ sẽ tự hết hiệu lực khi quá thời hạn `exp`.
- **Phân quyền `USER` / `ADMIN`:** Quyền luôn được lấy trực tiếp từ cột `users.role` trong PostgreSQL (không tin dữ liệu `role` từ request hay payload chưa đối chiếu DB). API yêu cầu quyền `ADMIN` trả `403 Forbidden` nếu tài khoản hiện tại chỉ có role `USER`.

### Danh sách khóa học công khai

- **Method & Path:** `GET /api/courses`
- **Xác thực:** Không yêu cầu.
- **Query parameters:** `search` (tùy chọn, tìm theo tên khóa học), `page` (mặc định `1`), `per_page` (mặc định `10`, tối đa `50`).
- **Mục đích:** Trả về danh sách các khóa học có trạng thái `PUBLISHED`.

**Phản hồi thành công (`200 OK`):**

```json
{
  "courses": [
    {
      "id": 1,
      "title": "Lập trình Python cơ bản",
      "description": "Khóa học nhập môn Python cho người mới.",
      "thumbnail": null,
      "price": 0.0
    }
  ],
  "pagination": {
    "page": 1,
    "per_page": 10,
    "total": 1,
    "pages": 1
  }
}
```

**Lỗi thường gặp:** `400` (`page < 1`, `per_page` ngoài khoảng `1–50`, hoặc không phải số nguyên).

### Chi tiết khóa học công khai

- **Method & Path:** `GET /api/courses/{id}`
- **Xác thực:** Không yêu cầu.
- **Mục đích:** Trả thông tin chi tiết của khóa học `PUBLISHED` và danh sách metadata bài học sắp xếp theo `position` tăng dần (không lộ `content` và `video_url`).

**Phản hồi thành công (`200 OK`):**

```json
{
  "course": {
    "id": 1,
    "title": "Lập trình Python cơ bản",
    "description": "Khóa học nhập môn Python cho người mới.",
    "thumbnail": null,
    "price": 0.0,
    "lessons": [
      {
        "id": 10,
        "title": "Bài 1: Cài đặt Python",
        "position": 1
      }
    ]
  }
}
```

**Lỗi thường gặp:** `404` (khóa học không tồn tại hoặc chưa ở trạng thái `PUBLISHED`).

### Đăng ký khóa học (giả lập)

- **Method & Path:** `POST /api/courses/{id}/enroll`
- **Xác thực:** Bắt buộc JWT hợp lệ (`Authorization: Bearer <access_token>`) với quyền `USER`.
- **Mục đích:** Tạo bản ghi trong bảng `enrollments` cho người dùng hiện tại (`g.current_user`), không tích hợp thanh toán thật và không nhận `user_id` từ client.

**Phản hồi thành công (`201 Created`):**

```json
{
  "message": "Đăng ký khóa học thành công.",
  "enrollment": {
    "id": 1,
    "course_id": 10,
    "enrolled_at": "2026-12-24T14:55:00+00:00"
  }
}
```

**Lỗi thường gặp:** `401` (thiếu/sai token), `403` (tài khoản `ADMIN`), `404` (khóa học không tồn tại hoặc chưa `PUBLISHED`), `409` (đã đăng ký khóa học này).

### Khóa học của tôi

- **Method & Path:** `GET /api/my-courses`
- **Xác thực:** Bắt buộc JWT hợp lệ (`Authorization: Bearer <access_token>`) với quyền `USER`.
- **Mục đích:** Trả danh sách các khóa học mà tài khoản `USER` hiện tại đã đăng ký, sắp xếp mới nhất trước.

**Phản hồi thành công (`200 OK`):**

```json
{
  "courses": [
    {
      "id": 10,
      "title": "Lập trình Python cơ bản",
      "description": "Khóa học nhập môn Python cho người mới.",
      "thumbnail": null,
      "price": 0.0,
      "enrollment": {
        "id": 1,
        "enrolled_at": "2026-12-24T14:55:00+00:00"
      }
    }
  ]
}
```

**Lỗi thường gặp:** `401` (thiếu/sai token), `403` (tài khoản `ADMIN`).

### Xem nội dung bài học

- **Method & Path:** `GET /api/lessons/{lesson_id}`
- **Xác thực:** Bắt buộc JWT hợp lệ (`Authorization: Bearer <access_token>`) với quyền `USER` và đã đăng ký khóa học chứa bài học đó.
- **Mục đích:** Trả nội dung chi tiết bài học gồm `content` và `video_url`. Tài khoản `ADMIN` không truy cập endpoint này trong phạm vi MVP hiện tại.

**Phản hồi thành công (`200 OK`):**

```json
{
  "lesson": {
    "id": 1,
    "course_id": 1,
    "title": "Bài học đầu tiên",
    "content": "Nội dung bài học...",
    "video_url": "https://example.com/video",
    "position": 1,
    "is_completed": false,
    "completed_at": null
  }
}
```

**Lỗi thường gặp:** `401` (thiếu/sai token), `403` (chưa đăng ký khóa học hoặc tài khoản `ADMIN`), `404` (bài học không tồn tại).

### Đánh dấu bài học đã hoàn thành

- **Method & Path:** `POST /api/lessons/{lesson_id}/complete`
- **Xác thực:** Bắt buộc JWT hợp lệ (`Authorization: Bearer <access_token>`) với quyền `USER` và đã đăng ký khóa học chứa bài học đó.
- **Mục đích:** Lưu trạng thái `is_completed = true` và thời gian `completed_at` vào bảng `lesson_progress` cho người dùng hiện tại (`g.current_user`). Gọi lại nhiều lần không tạo bản ghi trùng.

**Phản hồi thành công (`200 OK`):**

```json
{
  "message": "Bài học đã được đánh dấu hoàn thành."
}
```

**Nếu bài học đã hoàn thành trước đó (`200 OK`):**

```json
{
  "message": "Bài học này đã được đánh dấu hoàn thành trước đó."
}
```

**Lỗi thường gặp:** `401` (thiếu/sai token), `403` (chưa đăng ký khóa học hoặc tài khoản `ADMIN`), `404` (bài học không tồn tại).

### Danh sách khóa học (ADMIN)

- **Method & Path:** `GET /api/admin/courses`
- **Xác thực:** Bắt buộc JWT hợp lệ (`Authorization: Bearer <access_token>`) với quyền `ADMIN`.
- **Mục đích:** Trả về toàn bộ khóa học (`DRAFT`, `PUBLISHED`, `ARCHIVED`) có phân trang. Do bảng `courses` chưa có cột `updated_at`, danh sách được sắp xếp ổn định theo `created_at` giảm dần rồi `id` giảm dần.
- **Query parameters:** `page` (mặc định `1`, >= `1`), `per_page` (mặc định `10`, từ `1` đến `50`).

**Phản hồi thành công (`200 OK`):**

```json
{
  "courses": [
    {
      "id": 1,
      "title": "Lập trình Python cơ bản",
      "description": "Khóa học dành cho người mới bắt đầu.",
      "thumbnail": "https://example.com/python.jpg",
      "price": 0.0,
      "status": "DRAFT",
      "created_at": "2026-12-28T09:10:00+00:00"
    }
  ],
  "pagination": {
    "page": 1,
    "per_page": 10,
    "total": 1,
    "pages": 1
  }
}
```

**Lỗi thường gặp:** `400` (`page` hoặc `per_page` không hợp lệ), `401` (thiếu/sai token), `403` (tài khoản `USER`).

### Tạo khóa học (ADMIN)

- **Method & Path:** `POST /api/admin/courses`
- **Xác thực:** Bắt buộc JWT hợp lệ (`Authorization: Bearer <access_token>`) với quyền `ADMIN`.
- **Mục đích:** Tạo khóa học mới. Backend luôn tự gán `status = DRAFT` và bỏ qua `id`, `created_at`, `status` do client gửi kèm.

**Request body:**

```json
{
  "title": "Lập trình Python cơ bản",
  "description": "Khóa học dành cho người mới bắt đầu.",
  "thumbnail": "https://example.com/python.jpg",
  "price": 0
}
```

**Phản hồi thành công (`201 Created`):**

```json
{
  "message": "Tạo khóa học thành công.",
  "course": {
    "id": 1,
    "title": "Lập trình Python cơ bản",
    "description": "Khóa học dành cho người mới bắt đầu.",
    "thumbnail": "https://example.com/python.jpg",
    "price": 0.0,
    "status": "DRAFT",
    "created_at": "2026-12-28T09:10:00+00:00"
  }
}
```

**Lỗi thường gặp:** `400` (thiếu/rỗng/quá dài `title`, `thumbnail` > 500 ký tự, `price` âm hoặc không hợp lệ), `401` (thiếu/sai token), `403` (tài khoản `USER`).

### Cập nhật khóa học (ADMIN)

- **Method & Path:** `PUT /api/admin/courses/{course_id}`
- **Xác thực:** Bắt buộc JWT hợp lệ (`Authorization: Bearer <access_token>`) với quyền `ADMIN`.
- **Mục đích:** Cập nhật từng phần các trường cho phép (`title`, `description`, `thumbnail`, `price`, `status`). Trường nào không gửi sẽ giữ nguyên giá trị cũ; bỏ qua `id`, `created_at` và các trường ngoài danh sách.

**Request body (có thể gửi một hoặc nhiều trường):**

```json
{
  "title": "Lập trình Python nâng cao",
  "description": "Cập nhật mô tả khóa học.",
  "thumbnail": "https://example.com/python-v2.jpg",
  "price": 250000,
  "status": "PUBLISHED"
}
```

**Phản hồi thành công (`200 OK`):**

```json
{
  "message": "Cập nhật khóa học thành công.",
  "course": {
    "id": 1,
    "title": "Lập trình Python nâng cao",
    "description": "Cập nhật mô tả khóa học.",
    "thumbnail": "https://example.com/python-v2.jpg",
    "price": 250000.0,
    "status": "PUBLISHED",
    "created_at": "2026-12-28T09:10:00+00:00"
  }
}
```

**Lỗi thường gặp:** `400` (dữ liệu không hợp lệ: `title` rỗng/quá 200 ký tự, `thumbnail` quá 500 ký tự, `price` âm/null/bool/NaN/Infinity/vượt giới hạn, `status` ngoài `DRAFT`/`PUBLISHED`/`ARCHIVED`), `401` (thiếu/sai token), `403` (tài khoản `USER`), `404` (khóa học không tồn tại).

### Ẩn khóa học (ADMIN)

- **Method & Path:** `DELETE /api/admin/courses/{course_id}`
- **Xác thực:** Bắt buộc JWT hợp lệ (`Authorization: Bearer <access_token>`) với quyền `ADMIN`.
- **Mục đích:** Ẩn khóa học bằng cách chuyển `status` sang `ARCHIVED`, **không xóa cứng** khỏi database nhằm bảo toàn dữ liệu `lessons`, `enrollments` và `lesson_progress` liên quan. Gọi lại trên khóa học đã `ARCHIVED` vẫn an toàn và trả `200 OK`.

**Phản hồi thành công (`200 OK`):**

```json
{
  "message": "Đã ẩn khóa học thành công.",
  "course": {
    "id": 1,
    "title": "Lập trình Python nâng cao",
    "description": "Cập nhật mô tả khóa học.",
    "thumbnail": "https://example.com/python-v2.jpg",
    "price": 250000.0,
    "status": "ARCHIVED",
    "created_at": "2026-12-28T09:10:00+00:00"
  }
}
```

**Nếu khóa học đã `ARCHIVED` trước đó (`200 OK`):**

```json
{
  "message": "Khóa học đã được ẩn trước đó.",
  "course": {
    "id": 1,
    "title": "Lập trình Python nâng cao",
    "description": "Cập nhật mô tả khóa học.",
    "thumbnail": "https://example.com/python-v2.jpg",
    "price": 250000.0,
    "status": "ARCHIVED",
    "created_at": "2026-12-28T09:10:00+00:00"
  }
}
```

**Lỗi thường gặp:** `401` (thiếu/sai token), `403` (tài khoản `USER`), `404` (khóa học không tồn tại).

### Định dạng lỗi mặc định

```json
{
  "error": "Not Found",
  "message": "The requested URL was not found on the server. If you entered the URL manually please check your spelling and try again.",
  "status_code": 404
}
```

## 2. Endpoint dự kiến cho các giai đoạn tiếp theo (chưa triển khai)

Các endpoint MVP cốt lõi đã hoàn tất ở mục 1. Các hạng mục dự kiến tiếp theo gồm giao diện Website và kiểm thử tích hợp mở rộng.
