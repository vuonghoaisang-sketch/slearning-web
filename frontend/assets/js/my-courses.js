// Xử lý trang Khóa học của tôi (GET /api/my-courses).
const myCoursesStateBox = document.getElementById("my-courses-state");
const myCoursesStateMessage = document.getElementById("my-courses-state-message");
const myCoursesStateActions = document.getElementById("my-courses-state-actions");
const myCoursesGrid = document.getElementById("my-courses-grid");

function showMyCoursesState(message, { isError = false, actionLink = null, showRetry = false } = {}) {
  myCoursesGrid.replaceChildren();
  myCoursesStateActions.replaceChildren();
  myCoursesStateBox.hidden = false;
  myCoursesStateBox.className = isError ? "state-box state-error" : "state-box";
  myCoursesStateMessage.textContent = message;

  if (actionLink) {
    const link = document.createElement("a");
    link.className = actionLink.className || "btn btn-primary btn-sm";
    link.href = actionLink.href;
    link.textContent = actionLink.label;
    myCoursesStateActions.appendChild(link);
  }

  if (showRetry) {
    const retryBtn = document.createElement("button");
    retryBtn.type = "button";
    retryBtn.className = "btn btn-secondary btn-sm";
    retryBtn.textContent = "Thử lại";
    retryBtn.addEventListener("click", loadMyCourses);
    myCoursesStateActions.appendChild(retryBtn);
  }
}

function createEnrolledCourseCard(course) {
  const card = document.createElement("article");
  card.className = "course-card";

  const thumb = document.createElement("div");
  thumb.className = "course-thumb";
  fillThumbnail(thumb, course.thumbnail, course.title);

  const body = document.createElement("div");
  body.className = "course-card-body";

  const title = document.createElement("h2");
  title.className = "course-title";
  title.textContent = course.title;

  const description = document.createElement("p");
  description.className = "course-description";
  description.textContent = course.description || "Chưa có mô tả cho khóa học này.";

  const enrolledAtText = document.createElement("p");
  enrolledAtText.className = "enrollment-date";
  const enrolledDate = course.enrollment ? formatDateTime(course.enrollment.enrolled_at) : "—";
  enrolledAtText.textContent = `Ngày đăng ký: ${enrolledDate}`;

  const footer = document.createElement("div");
  footer.className = "course-card-footer";

  const price = document.createElement("span");
  price.className = "course-price";
  price.textContent = formatPrice(course.price);

  const detailLink = document.createElement("a");
  detailLink.className = "btn btn-primary";
  detailLink.href = `./course-detail.html?id=${encodeURIComponent(course.id)}`;
  detailLink.textContent = "Xem chi tiết";

  footer.appendChild(price);
  footer.appendChild(detailLink);
  body.appendChild(title);
  body.appendChild(description);
  body.appendChild(enrolledAtText);
  body.appendChild(footer);
  card.appendChild(thumb);
  card.appendChild(body);
  return card;
}

async function loadMyCourses() {
  const token = getStoredToken();
  if (!token) {
    showMyCoursesState("Vui lòng đăng nhập bằng tài khoản học viên để xem khóa học của bạn.", {
      actionLink: { href: "./login.html", label: "Đăng nhập" },
    });
    return;
  }

  showMyCoursesState("Đang tải danh sách khóa học đã đăng ký...");

  try {
    const response = await fetch(`${API_BASE_URL}/api/my-courses`, {
      method: "GET",
      headers: {
        Accept: "application/json",
        Authorization: `Bearer ${token}`,
      },
    });

    if (response.status === 401) {
      clearAuth();
      renderAuthNav(null);
      showMyCoursesState("Phiên đăng nhập không hợp lệ hoặc đã hết hạn. Vui lòng đăng nhập lại.", {
        isError: true,
        actionLink: { href: "./login.html", label: "Đăng nhập lại" },
      });
      return;
    }

    if (response.status === 403) {
      showMyCoursesState("Trang này chỉ dành cho tài khoản học viên (USER).", {
        actionLink: {
          href: "../index.html",
          label: "Về danh sách khóa học",
          className: "btn btn-secondary btn-sm",
        },
      });
      return;
    }

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }

    const data = await response.json();
    const courses = Array.isArray(data.courses) ? data.courses : [];

    if (courses.length === 0) {
      showMyCoursesState("Bạn chưa đăng ký khóa học nào.", {
        actionLink: { href: "../index.html", label: "Khám phá khóa học" },
      });
      return;
    }

    myCoursesStateBox.hidden = true;
    myCoursesGrid.replaceChildren();
    for (const course of courses) {
      myCoursesGrid.appendChild(createEnrolledCourseCard(course));
    }
  } catch (error) {
    showMyCoursesState(
      "Không thể tải danh sách khóa học của bạn. Vui lòng kiểm tra kết nối tới Backend và thử lại.",
      { isError: true, showRetry: true }
    );
    console.error("Lỗi khi gọi GET /api/my-courses:", error);
  }
}

function handleAuthStateForMyCourses(authState) {
  const user = authState ? authState.user : null;
  if (!user) {
    showMyCoursesState("Vui lòng đăng nhập bằng tài khoản học viên để xem khóa học của bạn.", {
      actionLink: { href: "./login.html", label: "Đăng nhập" },
    });
    return;
  }

  if (user.role === "ADMIN") {
    showMyCoursesState("Trang này chỉ dành cho tài khoản học viên (USER).", {
      actionLink: {
        href: "../index.html",
        label: "Về danh sách khóa học",
        className: "btn btn-secondary btn-sm",
      },
    });
    return;
  }

  loadMyCourses();
}

document.addEventListener("slearning:auth-changed", (event) => {
  handleAuthStateForMyCourses(event.detail);
});

document.addEventListener("DOMContentLoaded", () => {
  if (window.SLEARNING_AUTH_STATE) {
    handleAuthStateForMyCourses(window.SLEARNING_AUTH_STATE);
  }
});
