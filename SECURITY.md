# Chính sách bảo mật (Security Policy)

**Slearning Web** là dự án học tập cá nhân đang trong quá trình phát triển.

## Báo cáo lỗ hổng bảo mật

Nếu phát hiện vấn đề bảo mật trong dự án, vui lòng **không đăng công khai** chi tiết lỗ hổng, khóa bí mật hoặc dữ liệu nhạy cảm trên Issue công khai.

Vui lòng báo cáo riêng thông qua tính năng **GitHub Security Advisories** của repository (`Security` → `Advisories` → `Report a vulnerability`).

## Nguyên tắc bảo mật khi sử dụng repository

- **Không bao giờ commit** file `.env`, mật khẩu database, `SECRET_KEY`, `JWT_SECRET_KEY`, token JWT, hoặc các file khóa/chứng chỉ (`*.pem`, `*.key`).
- Chỉ cập nhật `.env.example` bằng giá trị mẫu giả lập.
- Không lưu mật khẩu người dùng dạng văn bản thuần (mọi mật khẩu phải băm bằng `bcrypt`).
- Khi triển khai thực tế (`FLASK_ENV=production`), bắt buộc đặt khóa bí mật mạnh (>= 32 ký tự) và tắt chế độ debug (`FLASK_DEBUG=false`).
