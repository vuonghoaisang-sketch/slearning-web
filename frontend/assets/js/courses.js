// Xử lý trang danh sách khóa học công khai (GET /api/courses).
const COURSES_PER_PAGE = 9;

const state = {
  page: 1,
  search: "",
};

const searchForm = document.getElementById("search-form");
const searchInput = document.getElementById("search-input");
const clearSearchBtn = document.getElementById("clear-search-btn");
const resultSummary = document.getElementById("result-summary");
const stateBox = document.getElementById("catalog-state");
const stateMessage = document.getElementById("catalog-state-message");
const retryBtn = document.getElementById("retry-btn");
const coursesGrid = document.getElementById("courses-grid");
const paginationNav = document.getElementById("pagination");
const prevPageBtn = document.getElementById("prev-page-btn");
const nextPageBtn = document.getElementById("next-page-btn");
const pageInfo = document.getElementById("page-info");

function readInitialQuery() {
  const params = new URLSearchParams(window.location.search);
  const rawPage = Number.parseInt(params.get("page") || "1", 10);
  state.page = Number.isInteger(rawPage) && rawPage >= 1 ? rawPage : 1;
  state.search = (params.get("search") || "").trim();
  searchInput.value = state.search;
  clearSearchBtn.hidden = state.search === "";
}

function syncUrlQuery() {
  const params = new URLSearchParams();
  if (state.search) {
    params.set("search", state.search);
  }
  if (state.page > 1) {
    params.set("page", String(state.page));
  }
  const queryString = params.toString();
  const nextUrl = queryString ? `${window.location.pathname}?${queryString}` : window.location.pathname;
  window.history.replaceState(null, "", nextUrl);
}

function showState(message, { isError = false, showRetry = false } = {}) {
  stateBox.hidden = false;
  stateBox.className = isError ? "state-box state-error" : "state-box";
  stateMessage.textContent = message;
  retryBtn.hidden = !showRetry;
}

function hideState() {
  stateBox.hidden = true;
  stateBox.className = "state-box";
  retryBtn.hidden = true;
}

function createCourseCard(course) {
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

  const footer = document.createElement("div");
  footer.className = "course-card-footer";

  const price = document.createElement("span");
  price.className = "course-price";
  price.textContent = formatPrice(course.price);

  const detailLink = document.createElement("a");
  detailLink.className = "btn btn-primary";
  detailLink.href = `./pages/course-detail.html?id=${encodeURIComponent(course.id)}`;
  detailLink.textContent = "Xem chi tiết";

  footer.appendChild(price);
  footer.appendChild(detailLink);
  body.appendChild(title);
  body.appendChild(description);
  body.appendChild(footer);
  card.appendChild(thumb);
  card.appendChild(body);
  return card;
}

function renderPagination(pagination) {
  if (!pagination || pagination.pages <= 1) {
    paginationNav.hidden = true;
    return;
  }

  paginationNav.hidden = false;
  pageInfo.textContent = `Trang ${pagination.page} / ${pagination.pages}`;
  prevPageBtn.disabled = pagination.page <= 1;
  nextPageBtn.disabled = pagination.page >= pagination.pages;
}

async function loadCourses() {
  syncUrlQuery();
  clearSearchBtn.hidden = state.search === "";
  coursesGrid.replaceChildren();
  paginationNav.hidden = true;
  resultSummary.textContent = "";
  showState("Đang tải danh sách khóa học...");

  const params = new URLSearchParams({
    page: String(state.page),
    per_page: String(COURSES_PER_PAGE),
  });
  if (state.search) {
    params.set("search", state.search);
  }

  const url = `${API_BASE_URL}/api/courses?${params.toString()}`;

  try {
    const response = await fetch(url, {
      method: "GET",
      headers: { Accept: "application/json" },
    });

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }

    const data = await response.json();
    const courses = Array.isArray(data.courses) ? data.courses : [];
    const pagination = data.pagination || { page: 1, per_page: COURSES_PER_PAGE, total: 0, pages: 0 };

    if (courses.length === 0) {
      if (state.search) {
        showState(`Không tìm thấy khóa học nào khớp với "${state.search}".`);
      } else {
        showState("Hiện chưa có khóa học nào được xuất bản.");
      }
      resultSummary.textContent = "0 khóa học";
      return;
    }

    hideState();
    resultSummary.textContent = state.search
      ? `Tìm thấy ${pagination.total} khóa học cho "${state.search}".`
      : `Đang hiển thị ${pagination.total} khóa học.`;

    for (const course of courses) {
      coursesGrid.appendChild(createCourseCard(course));
    }
    renderPagination(pagination);
  } catch (error) {
    showState("Không thể tải danh sách khóa học. Vui lòng kiểm tra kết nối tới Backend và thử lại.", {
      isError: true,
      showRetry: true,
    });
    console.error("Lỗi khi gọi GET /api/courses:", error);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  readInitialQuery();

  searchForm.addEventListener("submit", (event) => {
    event.preventDefault();
    state.search = searchInput.value.trim();
    state.page = 1;
    loadCourses();
  });

  clearSearchBtn.addEventListener("click", () => {
    searchInput.value = "";
    state.search = "";
    state.page = 1;
    loadCourses();
  });

  prevPageBtn.addEventListener("click", () => {
    if (state.page > 1) {
      state.page -= 1;
      loadCourses();
    }
  });

  nextPageBtn.addEventListener("click", () => {
    state.page += 1;
    loadCourses();
  });

  retryBtn.addEventListener("click", loadCourses);

  loadCourses();
});
