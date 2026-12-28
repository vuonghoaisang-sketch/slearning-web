// Xử lý trang chi tiết khóa học công khai (GET /api/courses/<course_id>).
const detailStateBox = document.getElementById("detail-state");
const detailStateMessage = document.getElementById("detail-state-message");
const detailRetryBtn = document.getElementById("detail-retry-btn");
const courseDetail = document.getElementById("course-detail");
const detailThumbnail = document.getElementById("detail-thumbnail");
const detailTitle = document.getElementById("detail-title");
const detailPrice = document.getElementById("detail-price");
const detailDescription = document.getElementById("detail-description");
const lessonsEmpty = document.getElementById("lessons-empty");
const lessonsList = document.getElementById("lessons-list");

function getCourseIdFromUrl() {
  const params = new URLSearchParams(window.location.search);
  const rawId = params.get("id") || "";
  if (!/^\d+$/.test(rawId)) {
    return null;
  }
  const parsed = Number.parseInt(rawId, 10);
  return parsed >= 1 ? parsed : null;
}

function showDetailState(message, { isError = false, showRetry = false } = {}) {
  courseDetail.hidden = true;
  detailStateBox.hidden = false;
  detailStateBox.className = isError ? "state-box state-error" : "state-box";
  detailStateMessage.textContent = message;
  detailRetryBtn.hidden = !showRetry;
}

function renderLessons(lessons) {
  lessonsList.replaceChildren();

  if (!Array.isArray(lessons) || lessons.length === 0) {
    lessonsEmpty.hidden = false;
    return;
  }

  lessonsEmpty.hidden = true;
  for (const lesson of lessons) {
    const item = document.createElement("li");
    item.className = "lesson-item";

    const position = document.createElement("span");
    position.className = "lesson-position";
    position.textContent = `Bài ${lesson.position}`;

    const title = document.createElement("span");
    title.className = "lesson-title";
    title.textContent = lesson.title;

    // Chỉ hiển thị metadata công khai (position, title); không hiển thị content hay video_url.
    item.appendChild(position);
    item.appendChild(title);
    lessonsList.appendChild(item);
  }
}

async function loadCourseDetail() {
  const courseId = getCourseIdFromUrl();
  if (courseId === null) {
    showDetailState("Đường dẫn khóa học không hợp lệ. Vui lòng quay lại danh sách khóa học.", {
      isError: true,
    });
    return;
  }

  showDetailState("Đang tải thông tin khóa học...");

  try {
    const response = await fetch(`${API_BASE_URL}/api/courses/${courseId}`, {
      method: "GET",
      headers: { Accept: "application/json" },
    });

    if (response.status === 404) {
      showDetailState("Không tìm thấy khóa học hoặc khóa học chưa được xuất bản.", {
        isError: true,
      });
      return;
    }

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }

    const data = await response.json();
    const course = data.course;
    if (!course) {
      throw new Error("Thiếu dữ liệu course trong phản hồi.");
    }

    document.title = `${course.title} - Slearning`;
    fillThumbnail(detailThumbnail, course.thumbnail, course.title);
    detailTitle.textContent = course.title;
    detailPrice.textContent = formatPrice(course.price);
    detailDescription.textContent = course.description || "Chưa có mô tả cho khóa học này.";
    renderLessons(course.lessons);

    detailStateBox.hidden = true;
    courseDetail.hidden = false;
  } catch (error) {
    showDetailState("Không thể tải thông tin khóa học. Vui lòng kiểm tra kết nối tới Backend và thử lại.", {
      isError: true,
      showRetry: true,
    });
    console.error("Lỗi khi gọi GET /api/courses/<id>:", error);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  detailRetryBtn.addEventListener("click", loadCourseDetail);
  loadCourseDetail();
});
