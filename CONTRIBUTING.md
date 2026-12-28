# Hướng dẫn đóng góp (Contributing Guide)

Cảm ơn bạn đã tham gia phát triển dự án học tập **Slearning Web**.

## Quy ước chung

- Giữ mã nguồn đơn giản, ngắn gọn, tên biến và tên hàm rõ nghĩa.
- Không thêm Design Pattern, lớp trừu tượng hoặc thư viện ngoài phạm vi khi chưa có nhu cầu thực tế.
- Viết comment tiếng Việt ở những đoạn xử lý cần giải thích lý do hoặc ràng buộc nghiệp vụ.
- Không lặp lại cùng một logic nghiệp vụ ở nhiều nơi.
- Frontend không dùng `innerHTML` với dữ liệu động chưa được làm sạch (ưu tiên `textContent`).

## Quy tắc bảo mật và Git

- Không bao giờ commit file `.env`, mật khẩu database, JWT secret hoặc token cá nhân.
- Chỉ cập nhật `.env.example` với giá trị giả lập khi bổ sung biến môi trường mới.
- Làm việc trên branch riêng cho từng tính năng và mở Pull Request trước khi gộp vào `main`.

## Kiểm tra trước khi gửi Pull Request

Tại thư mục `backend`, đảm bảo các lệnh sau chạy thành công:

```powershell
pytest
ruff check .
mypy app
```

Nếu có thay đổi về bảng hoặc cột trong `backend/app/models/`, hãy cập nhật migration Alembic tương ứng và đảm bảo tài liệu trong `docs/` luôn đồng bộ.
