"""Script tạo dữ liệu mẫu bền vững vào PostgreSQL cho Slearning (phục vụ chạy thử & demo local).

Cảnh báo: Chỉ dùng cho môi trường phát triển/demo local. Không dùng tài khoản và mật khẩu mẫu
này trên môi trường production.

Cách chạy:
    cd backend
    python seed_demo.py

Tính chất an toàn:
- Idempotent: có thể chạy nhiều lần mà không tạo bản ghi trùng.
- Không xóa dữ liệu hiện có, không reset database, không ghi đè mật khẩu/thông tin tài khoản cũ.
- Chỉ thêm các bản ghi còn thiếu theo đúng quan hệ khóa ngoại của 5 bảng hiện có.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import bcrypt
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, sessionmaker

from app import create_app
from app.models.course import Course, CourseStatus, CourseTopic
from app.models.enrollment import Enrollment
from app.models.lesson import Lesson
from app.models.lesson_progress import LessonProgress
from app.models.user import User, UserRole

DEMO_USERS: list[dict[str, str]] = [
    {
        "email": "admin@slearning.com",
        "username": "admin",
        "full_name": "Slearning Admin",
        "password": "Admin@123",
        "role": UserRole.ADMIN,
    },
    {
        "email": "user@slearning.com",
        "username": "student",
        "full_name": "Nguyen Van An",
        "password": "User@123",
        "role": UserRole.USER,
    },
]

DEMO_COURSES: list[dict[str, object]] = [
    {
        "title": "HTML và CSS cơ bản",
        "description": (
            "Làm quen với cấu trúc trang web bằng HTML5 và cách tạo kiểu, bố cục gọn gàng "
            "bằng CSS3 dành cho người mới bắt đầu."
        ),
        "thumbnail": (
            "https://images.unsplash.com/photo-1542831371-29b0f74f9713"
            "?auto=format&fit=crop&w=960&q=80"
        ),
        "topic": CourseTopic.FRONTEND,
        "price": Decimal("0.00"),
        "status": CourseStatus.PUBLISHED,
        "lessons": [
            {
                "position": 1,
                "title": "Tổng quan về Web và cấu trúc tài liệu HTML",
                "video_url": None,
                "content": (
                    "Giới thiệu: Mọi trang web đều bắt đầu từ tệp HTML.\n\n"
                    "Nội dung chính:\n"
                    "- Hiểu vai trò của trình duyệt, HTML (khung nội dung) và CSS (giao diện).\n"
                    "- Cấu trúc chuẩn gồm <!DOCTYPE html>, <html>, <head> và <body>.\n"
                    "- Thực hành tạo trang giới thiệu bản thân đầu tiên với <h1>, <p> và <a>."
                ),
            },
            {
                "position": 2,
                "title": "Các thẻ văn bản, hình ảnh và danh sách thông dụng",
                "video_url": None,
                "content": (
                    "Giới thiệu: Trình bày nội dung rõ ràng giúp người đọc dễ theo dõi.\n\n"
                    "Nội dung chính:\n"
                    "- Sử dụng nhóm thẻ tiêu đề <h1> đến <h6> đúng phân cấp.\n"
                    "- Chèn hình ảnh với thẻ <img> và thuộc tính alt mô tả ảnh.\n"
                    "- Tạo danh sách không thứ tự <ul> và có thứ tự <ol> cho mục lục."
                ),
            },
            {
                "position": 3,
                "title": "Làm quen CSS, màu sắc và Box Model",
                "video_url": None,
                "content": (
                    "Giới thiệu: CSS giúp trang web có màu sắc, khoảng cách và độ tương phản tốt.\n\n"
                    "Nội dung chính:\n"
                    "- Kết nối file CSS ngoài bằng thẻ <link rel=\"stylesheet\">.\n"
                    "- Hiểu 4 lớp của Box Model: content, padding, border và margin.\n"
                    "- Chọn màu nền đơn sắc, cỡ chữ và khoảng cách dòng dễ đọc."
                ),
            },
            {
                "position": 4,
                "title": "Sắp xếp bố cục hiện đại với Flexbox",
                "video_url": None,
                "content": (
                    "Giới thiệu: Flexbox giúp căn chỉnh các khối theo hàng hoặc cột rất linh hoạt.\n\n"
                    "Nội dung chính:\n"
                    "- Sử dụng display: flex, justify-content và align-items.\n"
                    "- Tạo thanh điều hướng ngang và lưới thẻ đơn giản.\n"
                    "- Kết hợp gap và flex-wrap để giao diện không bị tràn trên màn hình nhỏ."
                ),
            },
        ],
    },
    {
        "title": "JavaScript từ cơ bản đến thực hành",
        "description": (
            "Học cú pháp JavaScript nền tảng, xử lý sự kiện giao diện, thao tác DOM và gọi REST "
            "API để xây dựng trang web tương tác."
        ),
        "thumbnail": (
            "https://images.unsplash.com/photo-1555066931-4365d14bab8c"
            "?auto=format&fit=crop&w=960&q=80"
        ),
        "topic": CourseTopic.PROGRAMMING,
        "price": Decimal("249000.00"),
        "status": CourseStatus.PUBLISHED,
        "lessons": [
            {
                "position": 1,
                "title": "Biến, kiểu dữ liệu và câu lệnh điều kiện",
                "video_url": None,
                "content": (
                    "Giới thiệu: JavaScript là ngôn ngữ tạo ra các tương tác trên trình duyệt.\n\n"
                    "Nội dung chính:\n"
                    "- Khai báo biến bằng const và let (ưu tiên const khi không gán lại).\n"
                    "- Phân biệt string, number, boolean, null, undefined, array và object.\n"
                    "- Viết câu lệnh rẽ nhánh if / else và toán tử so sánh chặt ===."
                ),
            },
            {
                "position": 2,
                "title": "Hàm, vòng lặp và thao tác mảng",
                "video_url": None,
                "content": (
                    "Giới thiệu: Chia nhỏ logic thành hàm giúp mã nguồn dễ đọc và dễ tái sử dụng.\n\n"
                    "Nội dung chính:\n"
                    "- Viết function truyền thống và arrow function gọn gàng.\n"
                    "- Duyệt dữ liệu bằng vòng lặp for và các phương thức map, filter.\n"
                    "- Thực hành lọc danh sách khóa học theo từ khóa người dùng nhập."
                ),
            },
            {
                "position": 3,
                "title": "Thao tác DOM và xử lý sự kiện người dùng",
                "video_url": None,
                "content": (
                    "Giới thiệu: DOM cho phép JavaScript đọc và cập nhật trực tiếp nội dung HTML.\n\n"
                    "Nội dung chính:\n"
                    "- Tìm phần tử bằng document.querySelector và querySelectorAll.\n"
                    "- Lắng nghe sự kiện click, input, submit bằng addEventListener.\n"
                    "- Cập nhật nội dung trang và kiểm tra dữ liệu form cơ bản."
                ),
            },
            {
                "position": 4,
                "title": "Gọi REST API với fetch và async/await",
                "video_url": None,
                "content": (
                    "Giới thiệu: Kết nối Frontend với Flask Backend để tải dữ liệu thật từ DB.\n\n"
                    "Nội dung chính:\n"
                    "- Sử dụng fetch() kèm async / await và khối try / catch.\n"
                    "- Gửi header Authorization: Bearer <token> cho các API bảo mật.\n"
                    "- Xử lý trạng thái tải dữ liệu, lỗi mạng và phản hồi JSON."
                ),
            },
        ],
    },
    {
        "title": "Python cho người mới bắt đầu",
        "description": (
            "Nền tảng lập trình Python rõ ràng, dễ hiểu: biến, hàm, cấu trúc dữ liệu, xử lý file "
            "và bước đầu xây dựng API với Flask."
        ),
        "thumbnail": (
            "https://images.unsplash.com/photo-1526379095098-d400fd0bf935"
            "?auto=format&fit=crop&w=960&q=80"
        ),
        "topic": CourseTopic.BACKEND,
        "price": Decimal("299000.00"),
        "status": CourseStatus.PUBLISHED,
        "lessons": [
            {
                "position": 1,
                "title": "Cài đặt Python và chạy chương trình đầu tiên",
                "video_url": None,
                "content": (
                    "Giới thiệu: Python nổi tiếng với cú pháp ngắn gọn, rất phù hợp cho người mới.\n\n"
                    "Nội dung chính:\n"
                    "- Kiểm tra phiên bản Python trong terminal bằng lệnh python --version.\n"
                    "- Hiểu cách thụt đầu dòng (indentation) thay cho dấu ngoặc nhọn.\n"
                    "- Viết chương trình nhập xuất cơ bản với print() và input()."
                ),
            },
            {
                "position": 2,
                "title": "Danh sách (list) và từ điển (dict)",
                "video_url": None,
                "content": (
                    "Giới thiệu: Hai cấu trúc dữ liệu dùng nhiều nhất khi làm việc với JSON.\n\n"
                    "Nội dung chính:\n"
                    "- Tạo, thêm, duyệt phần tử trong list.\n"
                    "- Lưu thông tin dạng cặp khóa-giá trị bằng dict.\n"
                    "- Biểu diễn danh sách khóa học mẫu bằng list các dict."
                ),
            },
            {
                "position": 3,
                "title": "Xây dựng hàm và xử lý ngoại lệ",
                "video_url": None,
                "content": (
                    "Giới thiệu: Viết mã chắc chắn giúp chương trình không dừng đột ngột khi lỗi.\n\n"
                    "Nội dung chính:\n"
                    "- Định nghĩa hàm bằng từ khóa def, truyền tham số và trả giá trị return.\n"
                    "- Bắt lỗi an toàn bằng try / except.\n"
                    "- Tạo và sử dụng môi trường ảo venv để quản lý thư viện riêng."
                ),
            },
            {
                "position": 4,
                "title": "Giới thiệu nhanh về Flask REST API",
                "video_url": None,
                "content": (
                    "Giới thiệu: Đưa mã Python lên thành dịch vụ API phục vụ cả Web và Android.\n\n"
                    "Nội dung chính:\n"
                    "- Tạo ứng dụng Flask cơ bản và định nghĩa route GET /api/health.\n"
                    "- Trả dữ liệu chuẩn JSON bằng hàm jsonify().\n"
                    "- Hiểu quy trình Backend đọc dữ liệu từ PostgreSQL và trả về client."
                ),
            },
        ],
    },
    {
        "title": "Flutter và Dart cơ bản",
        "description": (
            "Xây dựng ứng dụng Android đa màn hình bằng Flutter & Dart: layout cơ bản, điều hướng, "
            "form kiểm tra dữ liệu và tích hợp REST API."
        ),
        "thumbnail": (
            "https://images.unsplash.com/photo-1512941937669-90a1b58e7e9c"
            "?auto=format&fit=crop&w=960&q=80"
        ),
        "topic": CourseTopic.MOBILE,
        "price": Decimal("349000.00"),
        "status": CourseStatus.PUBLISHED,
        "lessons": [
            {
                "position": 1,
                "title": "Tổng quan Flutter và cấu trúc thư mục lib",
                "video_url": None,
                "content": (
                    "Giới thiệu: Flutter giúp xây dựng giao diện mượt mà từ một mã nguồn Dart.\n\n"
                    "Nội dung chính:\n"
                    "- Tổ chức thư mục lib gồm models, services, screens và widgets.\n"
                    "- Phân biệt StatelessWidget và StatefulWidget.\n"
                    "- Vai trò của hàm main() và MaterialApp khi khởi chạy ứng dụng."
                ),
            },
            {
                "position": 2,
                "title": "Scaffold, AppBar và bố cục Column / Row",
                "video_url": None,
                "content": (
                    "Giới thiệu: Dựng khung màn hình rõ ràng và dễ bảo trì bằng widget cơ bản.\n\n"
                    "Nội dung chính:\n"
                    "- Kết hợp Scaffold, AppBar, Padding, SizedBox, Row và Column.\n"
                    "- Sử dụng Expanded và Flexible để tránh lỗi RenderFlex overflow.\n"
                    "- Áp dụng bảng màu đơn sắc đồng bộ giữa chế độ Sáng và Tối."
                ),
            },
            {
                "position": 3,
                "title": "Điều hướng màn hình và xử lý Form cơ bản",
                "video_url": None,
                "content": (
                    "Giới thiệu: Chuyển đổi mượt mà giữa Đăng nhập, Khóa học và Bài học.\n\n"
                    "Nội dung chính:\n"
                    "- Dùng Navigator.push, pop và pushAndRemoveUntil khi đăng xuất.\n"
                    "- Đọc dữ liệu nhập từ TextEditingController và kiểm tra lỗi errorText.\n"
                    "- Hiển thị thông báo ngắn gọn bằng SnackBar và hộp thoại AlertDialog."
                ),
            },
            {
                "position": 4,
                "title": "Kết nối Flask API bằng Dio và xác thực JWT",
                "video_url": None,
                "content": (
                    "Giới thiệu: Đưa dữ liệu thật từ PostgreSQL lên màn hình Flutter.\n\n"
                    "Nội dung chính:\n"
                    "- Khởi tạo ApiClient dùng chung với Dio và Interceptor gắn Bearer JWT.\n"
                    "- Chuyển JSON thành Model an toàn với factory fromJson().\n"
                    "- Xử lý đầy đủ 3 trạng thái Loading, Empty và Error có nút Thử lại."
                ),
            },
        ],
    },
]


def _hash_password(raw_password: str) -> str:
    """Hash mật khẩu bằng bcrypt kèm salt ngẫu nhiên giống cơ chế của auth route."""
    return bcrypt.hashpw(raw_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _print_counts(session: Session, label: str) -> None:
    """In tổng số bản ghi thực tế của 5 bảng hiện có."""
    from sqlalchemy import func

    counts = {
        "users": session.scalar(select(func.count(User.id))) or 0,
        "courses": session.scalar(select(func.count(Course.id))) or 0,
        "lessons": session.scalar(select(func.count(Lesson.id))) or 0,
        "enrollments": session.scalar(select(func.count(Enrollment.id))) or 0,
        "lesson_progress": session.scalar(select(func.count(LessonProgress.id))) or 0,
    }
    print(f"\n[{label}]")
    for table_name, total in counts.items():
        print(f"  - {table_name}: {total}")


def seed_demo_data() -> None:
    """Tạo dữ liệu demo còn thiếu vào PostgreSQL mà không xóa/ghi đè dữ liệu hiện có."""
    app = create_app()
    session_factory: sessionmaker[Session] = app.extensions["db_session_factory"]

    stats = {
        "users_created": 0,
        "users_existing": 0,
        "courses_created": 0,
        "courses_existing": 0,
        "lessons_created": 0,
        "lessons_existing": 0,
        "enrollments_created": 0,
        "enrollments_existing": 0,
        "progress_created": 0,
        "progress_existing": 0,
    }

    with session_factory() as session:
        _print_counts(session, "SỐ BẢN GHI TRƯỚC KHI SEED")

        # 1. Seed 2 tài khoản demo (không ghi đè nếu email hoặc username đã tồn tại)
        student_user: User | None = None
        for item in DEMO_USERS:
            existing_user = session.scalar(
                select(User).where(
                    or_(User.email == item["email"], User.username == item["username"])
                )
            )
            if existing_user is not None:
                stats["users_existing"] += 1
                if item["email"] == "user@slearning.com":
                    student_user = existing_user
                continue

            new_user = User(
                username=item["username"],
                full_name=item["full_name"],
                email=item["email"],
                password_hash=_hash_password(item["password"]),
                role=item["role"],
            )
            session.add(new_user)
            session.flush()
            stats["users_created"] += 1
            if item["email"] == "user@slearning.com":
                student_user = new_user

        # 2. Seed 4 khóa học PUBLISHED và 16 bài học tiếng Việt
        seeded_courses: list[Course] = []
        lessons_by_course_pos: dict[tuple[int, int], Lesson] = {}

        for course_item in DEMO_COURSES:
            title = str(course_item["title"])
            existing_course = session.scalar(select(Course).where(Course.title == title))
            if existing_course is not None:
                course = existing_course
                # Nâng cấp ảnh placeholder cũ sang ảnh thực tế (không ghi đè ảnh tùy chỉnh khác).
                new_thumb = str(course_item["thumbnail"])
                if course.thumbnail is None or "placehold.co" in course.thumbnail:
                    course.thumbnail = new_thumb
                # Gán chủ đề chuẩn nếu khóa học demo chưa có topic (không ghi đè topic tùy chỉnh).
                if not course.topic:
                    course.topic = str(course_item["topic"])
                stats["courses_existing"] += 1
            else:
                course = Course(
                    title=title,
                    description=str(course_item["description"]),
                    thumbnail=str(course_item["thumbnail"]),
                    topic=str(course_item["topic"]),
                    price=course_item["price"],  # type: ignore[arg-type]
                    status=str(course_item["status"]),
                )
                session.add(course)
                session.flush()
                stats["courses_created"] += 1

            seeded_courses.append(course)

            raw_lessons = course_item["lessons"]
            assert isinstance(raw_lessons, list)
            for lesson_item in raw_lessons:
                pos = int(lesson_item["position"])
                existing_lesson = session.scalar(
                    select(Lesson).where(
                        Lesson.course_id == course.id,
                        Lesson.position == pos,
                    )
                )
                if existing_lesson is not None:
                    lesson = existing_lesson
                    # Xóa URL example.com placeholder (không phải video thật); giữ nguyên URL thật.
                    if lesson.video_url and lesson.video_url.startswith("https://example.com/"):
                        lesson.video_url = None
                    stats["lessons_existing"] += 1
                else:
                    lesson = Lesson(
                        course_id=course.id,
                        title=str(lesson_item["title"]),
                        content=str(lesson_item["content"]),
                        video_url=lesson_item["video_url"],  # type: ignore[arg-type]
                        position=pos,
                    )
                    session.add(lesson)
                    session.flush()
                    stats["lessons_created"] += 1
                lessons_by_course_pos[(course.id, pos)] = lesson

        # 3. Đăng ký 2 khóa học đầu tiên cho tài khoản USER và tạo tiến độ học một phần
        if student_user is not None and student_user.role == UserRole.USER:
            plan: list[tuple[Course, list[int]]] = [
                (seeded_courses[0], [1, 2]),  # Khóa 1: hoàn thành 2/4 bài (50%)
                (seeded_courses[1], [1]),     # Khóa 2: hoàn thành 1/4 bài (25%)
            ]
            for course, completed_positions in plan:
                existing_enrollment = session.scalar(
                    select(Enrollment).where(
                        Enrollment.user_id == student_user.id,
                        Enrollment.course_id == course.id,
                    )
                )
                if existing_enrollment is not None:
                    stats["enrollments_existing"] += 1
                else:
                    session.add(Enrollment(user_id=student_user.id, course_id=course.id))
                    session.flush()
                    stats["enrollments_created"] += 1

                for pos in completed_positions:
                    lesson = lessons_by_course_pos.get((course.id, pos))
                    if lesson is None:
                        continue
                    existing_progress = session.scalar(
                        select(LessonProgress).where(
                            LessonProgress.user_id == student_user.id,
                            LessonProgress.lesson_id == lesson.id,
                        )
                    )
                    if existing_progress is not None:
                        stats["progress_existing"] += 1
                    else:
                        session.add(
                            LessonProgress(
                                user_id=student_user.id,
                                lesson_id=lesson.id,
                                is_completed=True,
                                completed_at=datetime.now(UTC),
                            )
                        )
                        stats["progress_created"] += 1

        session.commit()

        print("\n[KẾT QUẢ SEED]")
        print(f"  - users: tạo mới {stats['users_created']}, đã tồn tại {stats['users_existing']}")
        print(f"  - courses: tạo mới {stats['courses_created']}, đã tồn tại {stats['courses_existing']}")
        print(f"  - lessons: tạo mới {stats['lessons_created']}, đã tồn tại {stats['lessons_existing']}")
        print(
            f"  - enrollments: tạo mới {stats['enrollments_created']}, "
            f"đã tồn tại {stats['enrollments_existing']}"
        )
        print(
            f"  - lesson_progress: tạo mới {stats['progress_created']}, "
            f"đã tồn tại {stats['progress_existing']}"
        )

        _print_counts(session, "SỐ BẢN GHI SAU KHI SEED")


if __name__ == "__main__":
    seed_demo_data()
