// Xử lý trang chi tiết khóa học công khai (GET /api/courses/<course_id>)
// và đăng ký khóa học (POST /api/courses/<course_id>/enroll).
const detailStateBox = document.getElementById("detail-state");
const detailStateMessage = document.getElementById("detail-state-message");
const detailRetryBtn = document.getElementById("detail-retry-btn");
const courseDetail = document.getElementById("course-detail");
const detailThumbnail = document.getElementById("detail-thumbnail");
const detailTitle = document.getElementById("detail-title");
const detailPrice = document.getElementById("detail-price");
const detailDescription = document.getElementById("detail-description");
const enrollArea = document.getElementById("enroll-area");
const enrollMessage = document.getElementById("enroll-message");
const lessonsHint = document.getElementById("lessons-hint");
const lessonsEmpty = document.getElementById("lessons-empty");
const lessonsList = document.getElementById("lessons-list");

let currentCourseId = null;
let currentAuth = null;
let currentLessons = [];
let isCurrentUserEnrolled = false;
let isEnrolling = false;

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

function showEnrollMessage(message, variant) {
  enrollMessage.hidden = false;
  enrollMessage.textContent = message;
  enrollMessage.className = "state-box auth-message";
  if (variant === "error") {
    enrollMessage.classList.add("state-error");
  } else if (variant === "success") {
    enrollMessage.classList.add("state-success");
  }
}

function hideEnrollMessage() {
  enrollMessage.hidden = true;
  enrollMessage.textContent = "";
  enrollMessage.className = "state-box auth-message";
}

function renderLessons(lessons, canAccessLessons = false) {
  lessonsList.replaceChildren();

  if (!Array.isArray(lessons) || lessons.length === 0) {
    lessonsHint.hidden = true;
    lessonsEmpty.hidden = false;
    return;
  }

  lessonsEmpty.hidden = true;
  if (canAccessLessons) {
    lessonsHint.hidden = false;
    lessonsHint.textContent = "Nhấn vào một bài học để mở trang học bài.";
  } else {
    lessonsHint.hidden = true;
    lessonsHint.textContent = "";
  }

  for (const lesson of lessons) {
    const item = document.createElement("li");
    item.className = "lesson-item";

    const position = document.createElement("span");
    position.className = "lesson-position";
    position.textContent = `Bài ${lesson.position}`;

    const title = document.createElement("span");
    title.className = "lesson-title";
    title.textContent = lesson.title;

    // Chỉ tạo liên kết học bài khi tài khoản hiện tại là USER đã đăng ký khóa học.
    // Backend vẫn luôn là nơi kiểm tra quyền truy cập cuối cùng tại GET /api/lessons/<id>.
    if (canAccessLessons) {
      item.classList.add("lesson-item-clickable");
      const link = document.createElement("a");
      link.className = "lesson-link";
      link.href = `./lesson.html?id=${encodeURIComponent(lesson.id)}`;

      const action = document.createElement("span");
      action.className = "lesson-link-action";
      action.textContent = "Học bài →";

      link.appendChild(position);
      link.appendChild(title);
      link.appendChild(action);
      item.appendChild(link);
    } else {
      // Chỉ hiển thị metadata công khai (position, title); không hiển thị content hay video_url.
      item.appendChild(position);
      item.appendChild(title);
    }

    lessonsList.appendChild(item);
  }
}

function renderGuestEnrollPrompt() {
  enrollArea.replaceChildren();

  const note = document.createElement("p");
  note.className = "enroll-note";
  note.textContent = "Vui lòng đăng nhập bằng tài khoản học viên để đăng ký khóa học này.";

  const loginLink = document.createElement("a");
  loginLink.className = "btn btn-primary btn-sm";
  loginLink.href = "./login.html";
  loginLink.textContent = "Đăng nhập";

  enrollArea.appendChild(note);
  enrollArea.appendChild(loginLink);
}

function renderAdminNotice() {
  enrollArea.replaceChildren();

  const note = document.createElement("p");
  note.className = "enroll-note";
  note.textContent = "Tài khoản quản trị không sử dụng chức năng đăng ký khóa học.";

  enrollArea.appendChild(note);
}

function renderAlreadyEnrolled() {
  isCurrentUserEnrolled = true;
  renderLessons(currentLessons, true);

  enrollArea.replaceChildren();

  const statusText = document.createElement("span");
  statusText.className = "enrolled-badge";
  statusText.textContent = "Đã đăng ký";

  const myCoursesLink = document.createElement("a");
  myCoursesLink.className = "btn btn-secondary btn-sm";
  myCoursesLink.href = "./my-courses.html";
  myCoursesLink.textContent = "Xem khóa học của tôi";

  enrollArea.appendChild(statusText);
  enrollArea.appendChild(myCoursesLink);
}

async function handleEnrollClick(button) {
  if (isEnrolling || currentCourseId === null) {
    return;
  }

  const token = getStoredToken();
  if (!token) {
    clearAuth();
    renderAuthNav(null);
    renderGuestEnrollPrompt();
    showEnrollMessage("Vui lòng đăng nhập để đăng ký khóa học.", "error");
    return;
  }

  isEnrolling = true;
  button.disabled = true;
  button.textContent = "Đang đăng ký...";
  hideEnrollMessage();

  try {
    const response = await fetch(`${API_BASE_URL}/api/courses/${currentCourseId}/enroll`, {
      method: "POST",
      headers: {
        Accept: "application/json",
        Authorization: `Bearer ${token}`,
      },
    });

    const data = await response.json().catch(() => ({}));

    if (response.status === 401) {
      clearAuth();
      renderAuthNav(null);
      currentAuth = { user: null, status: "unauthorized" };
      isCurrentUserEnrolled = false;
      renderLessons(currentLessons, false);
      renderGuestEnrollPrompt();
      showEnrollMessage(
        data.error || "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.",
        "error"
      );
      return;
    }

    if (response.status === 403) {
      showEnrollMessage(data.error || "Bạn không có quyền đăng ký khóa học.", "error");
      return;
    }

    if (response.status === 404) {
      showEnrollMessage(
        data.error || "Không tìm thấy khóa học hoặc khóa học chưa được xuất bản.",
        "error"
      );
      return;
    }

    if (response.status === 409) {
      renderAlreadyEnrolled();
      showEnrollMessage(data.error || "Bạn đã đăng ký khóa học này rồi.", "success");
      return;
    }

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }

    renderAlreadyEnrolled();
    showEnrollMessage(data.message || "Đăng ký khóa học thành công.", "success");
  } catch (error) {
    showEnrollMessage(
      "Không thể kết nối tới Backend để đăng ký khóa học. Vui lòng thử lại.",
      "error"
    );
    console.error("Lỗi khi gọi POST /api/courses/<id>/enroll:", error);
  } finally {
    isEnrolling = false;
    if (button.isConnected) {
      button.disabled = false;
      button.textContent = "Đăng ký khóa học";
    }
  }
}

function renderEnrollButton() {
  enrollArea.replaceChildren();

  const enrollBtn = document.createElement("button");
  enrollBtn.type = "button";
  enrollBtn.className = "btn btn-primary";
  enrollBtn.textContent = "Đăng ký khóa học";
  enrollBtn.addEventListener("click", () => handleEnrollClick(enrollBtn));

  enrollArea.appendChild(enrollBtn);
}

async function checkIsEnrolled(courseId) {
  const token = getStoredToken();
  if (!token) {
    return { status: "unauthorized", enrolled: false };
  }

  try {
    const response = await fetch(`${API_BASE_URL}/api/my-courses`, {
      method: "GET",
      headers: {
        Accept: "application/json",
        Authorization: `Bearer ${token}`,
      },
    });

    if (response.status === 401) {
      return { status: "unauthorized", enrolled: false };
    }

    if (!response.ok) {
      return { status: "error", enrolled: false };
    }

    const data = await response.json();
    const courses = Array.isArray(data.courses) ? data.courses : [];
    const enrolled = courses.some((item) => item.id === courseId);
    return { status: "ok", enrolled };
  } catch (error) {
    console.error("Không thể kiểm tra trạng thái đăng ký qua /api/my-courses:", error);
    return { status: "error", enrolled: false };
  }
}

async function updateEnrollSection() {
  hideEnrollMessage();
  if (currentCourseId === null) {
    isCurrentUserEnrolled = false;
    renderLessons(currentLessons, false);
    enrollArea.replaceChildren();
    return;
  }

  if (!currentAuth) {
    isCurrentUserEnrolled = false;
    renderLessons(currentLessons, false);
    enrollArea.replaceChildren();
    const loading = document.createElement("span");
    loading.className = "muted";
    loading.textContent = "Đang kiểm tra trạng thái đăng nhập...";
    enrollArea.appendChild(loading);
    return;
  }

  const user = currentAuth.user;
  if (!user) {
    isCurrentUserEnrolled = false;
    renderLessons(currentLessons, false);
    renderGuestEnrollPrompt();
    return;
  }

  if (user.role === "ADMIN") {
    isCurrentUserEnrolled = false;
    renderLessons(currentLessons, false);
    renderAdminNotice();
    return;
  }

  enrollArea.replaceChildren();
  const checking = document.createElement("span");
  checking.className = "muted";
  checking.textContent = "Đang kiểm tra trạng thái đăng ký...";
  enrollArea.appendChild(checking);

  const expectedCourseId = currentCourseId;
  const check = await checkIsEnrolled(expectedCourseId);
  const stillSameUser =
    currentCourseId === expectedCourseId &&
    currentAuth &&
    currentAuth.user &&
    currentAuth.user.id === user.id &&
    currentAuth.user.role === "USER";
  if (!stillSameUser) {
    return;
  }

  if (check.status === "unauthorized") {
    clearAuth();
    renderAuthNav(null);
    currentAuth = { user: null, status: "unauthorized" };
    isCurrentUserEnrolled = false;
    renderLessons(currentLessons, false);
    renderGuestEnrollPrompt();
    return;
  }

  if (check.enrolled) {
    renderAlreadyEnrolled();
  } else {
    isCurrentUserEnrolled = false;
    renderLessons(currentLessons, false);
    renderEnrollButton();
  }
}

async function loadCourseDetail() {
  const courseId = getCourseIdFromUrl();
  currentCourseId = courseId;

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
    currentLessons = Array.isArray(course.lessons) ? course.lessons : [];
    renderLessons(currentLessons, isCurrentUserEnrolled);

    detailStateBox.hidden = true;
    courseDetail.hidden = false;
    updateEnrollSection();
  } catch (error) {
    showDetailState(
      "Không thể tải thông tin khóa học. Vui lòng kiểm tra kết nối tới Backend và thử lại.",
      {
        isError: true,
        showRetry: true,
      }
    );
    console.error("Lỗi khi gọi GET /api/courses/<id>:", error);
  }
}

document.addEventListener("slearning:auth-changed", (event) => {
  currentAuth = event.detail || { user: null, status: "none" };
  if (!courseDetail.hidden) {
    updateEnrollSection();
  }
});

document.addEventListener("DOMContentLoaded", () => {
  if (window.SLEARNING_AUTH_STATE) {
    currentAuth = window.SLEARNING_AUTH_STATE;
  }
  detailRetryBtn.addEventListener("click", loadCourseDetail);
  loadCourseDetail();
});
