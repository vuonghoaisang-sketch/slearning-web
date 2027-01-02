"""Tập hợp toàn bộ model SQLAlchemy cho hệ thống MVP Slearning Web."""

from app.extensions import Base
from app.models.cart_item import CartItem
from app.models.course import Course, CourseStatus
from app.models.enrollment import Enrollment
from app.models.lesson import Lesson
from app.models.lesson_progress import LessonProgress
from app.models.user import User, UserRole

__all__ = [
    "Base",
    "CartItem",
    "Course",
    "CourseStatus",
    "Enrollment",
    "Lesson",
    "LessonProgress",
    "User",
    "UserRole",
]
