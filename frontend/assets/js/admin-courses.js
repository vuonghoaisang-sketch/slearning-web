// Xử lý trang quản lý khóa học dành cho ADMIN:
// - GET /api/admin/courses
// - POST /api/admin/courses
// - PUT /api/admin/courses/<id>
// - DELETE /api/admin/courses/<id> (lưu trữ mềm sang ARCHIVED)
const ADMIN_COURSES_PER_PAGE = 10;
const COURSE_TITLE_MAX_LENGTH = 200;
const COURSE_THUMBNAIL_MAX_LENGTH = 500;
const COURSE_MAX_PRICE = 9999999999.99;

const accessStateBox = document.getElementById("admin-access-state");
const accessMessage = document.getElementById("admin-access-message");
const accessActions = document.getElementById("admin-access-actions");
const adminWorkspace = document.getElementById("admin-workspace");
const adminMessage = document.getElementById("admin-message");

const formSection = document.getElementById("course-form-section");
const courseFormTitle = document.getElementById("course-form-title");
const courseFormNote = document.getElementById("course-form-note");
const courseForm = document.getElementById("admin-course-form");
const titleInput = document.getElementById("course-title-input");
const descriptionInput = document.getElementById("course-description-input");
const thumbnailInput = document.getElementById("course-thumbnail-input");
const priceInput = document.getElementById("course-price-input");
const statusFieldGroup = document.getElementById("status-field-group");
const statusSelect = document.getElementById("course-status-select");
const submitBtn = document.getElementById("course-submit-btn");
const cancelBtn = document.getElementById("course-cancel-btn");
const resetBtn = document.getElementById("course-reset-btn");

const coursesSummary = document.getElementById("admin-courses-summary");
const reloadBtn = document.getElementById("admin-reload-btn");
const listStateBox = document.getElementById("admin-list-state");
const listStateMessage = document.getElementById("admin-list-state-message");
const retryBtn = document.getElementById("admin-retry-btn");
const tableWrap = document.getElementById("admin-table-wrap");
const coursesTbody = document.getElementById("admin-courses-tbody");
const paginationNav = document.getElementById("admin-pagination");
const prevBtn = document.getElementById("admin-prev-btn");
const nextBtn = document.getElementById("admin-next-btn");
const pageInfo = document.getElementById("admin-page-info");

let currentAuthUser = null;
let authVersion = 0;
let listRequestSeq = 0;
let activeListController = null;
let activeActionController = null;
let currentPage = 1;
let editingCourseId = null;
let isSubmitting = false;
let archivingCourseId = null;

function invalidateAdminRequests() {
  listRequestSeq += 1;
  if (activeListController) {
    activeListController.abort();
    activeListController = null;
  }
  if (activeActionController) {
    activeActionController.abort();
    activeActionController = null;
  }
}

function isSameAdminContext(requestAuthVersion, requestToken, requestUserId) {
  if (requestAuthVersion !== authVersion) {
    return false;
  }
  if (getStoredToken() !== requestToken) {
    return false;
  }
  if (
    !currentAuthUser ||
    currentAuthUser.id !== requestUserId ||
    currentAuthUser.role !== "ADMIN"
  ) {
    return false;
  }
  return true;
}

function isCurrentListRequest(requestId, requestAuthVersion, requestToken, requestUserId) {
  return (
    requestId === listRequestSeq &&
    isSameAdminContext(requestAuthVersion, requestToken, requestUserId)
  );
}

function getCourseStatusInfo(status) {
  if (status === "PUBLISHED") {
    return { label: "Đã xuất bản", className: "status-badge status-published" };
  }
  if (status === "ARCHIVED") {
    return { label: "Đã lưu trữ", className: "status-badge status-archived" };
  }
  return { label: "Nháp", className: "status-badge status-draft" };
}

function showAccessState(message, { isError = false, actionLink = null } = {}) {
  adminWorkspace.hidden = true;
  coursesTbody.replaceChildren();
  coursesSummary.textContent = "";
  hideAdminMessage();
  resetCourseForm();

  accessActions.replaceChildren();
  accessStateBox.hidden = false;
  accessStateBox.className = isError ? "state-box state-error" : "state-box";
  accessMessage.textContent = message;

  if (actionLink) {
    const link = document.createElement("a");
    link.className = actionLink.className || "btn btn-primary btn-sm";
    link.href = actionLink.href;
    link.textContent = actionLink.label;
    accessActions.appendChild(link);
  }
}

function showAdminMessage(message, variant) {
  adminMessage.hidden = false;
  adminMessage.textContent = message;
  adminMessage.className = "state-box auth-message";
  if (variant === "error") {
    adminMessage.classList.add("state-error");
  } else if (variant === "success") {
    adminMessage.classList.add("state-success");
  }
}

function hideAdminMessage() {
  adminMessage.hidden = true;
  adminMessage.textContent = "";
  adminMessage.className = "state-box auth-message";
}

function showListState(message, { isError = false, showRetry = false } = {}) {
  tableWrap.hidden = true;
  paginationNav.hidden = true;
  listStateBox.hidden = false;
  listStateBox.className = isError ? "state-box state-error" : "state-box";
  listStateMessage.textContent = message;
  retryBtn.hidden = !showRetry;
}

function handleUnauthorizedSession(message) {
  currentAuthUser = null;
  authVersion += 1;
  invalidateAdminRequests();
  clearAuth();
  renderAuthNav(null);
  showAccessState(message || "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", {
    isError: true,
    actionLink: { href: "./login.html", label: "Đăng nhập lại" },
  });
}

function resetCourseForm() {
  editingCourseId = null;
  courseForm.reset();
  priceInput.value = "0";
  statusSelect.value = "DRAFT";
  statusFieldGroup.hidden = true;
  courseFormTitle.textContent = "Tạo khóa học mới";
  courseFormNote.textContent = "Khóa học mới luôn được tạo ở trạng thái Nháp (DRAFT).";
  submitBtn.textContent = "Tạo khóa học";
  cancelBtn.hidden = true;
  resetBtn.hidden = false;
}

function startEditCourse(course) {
  editingCourseId = course.id;
  titleInput.value = course.title || "";
  descriptionInput.value = course.description || "";
  thumbnailInput.value = course.thumbnail || "";
  priceInput.value = String(course.price ?? 0);
  statusSelect.value = course.status || "DRAFT";
  statusFieldGroup.hidden = false;
  courseFormTitle.textContent = `Chỉnh sửa khóa học #${course.id}`;
  courseFormNote.textContent =
    "Cập nhật thông tin hoặc trạng thái (DRAFT, PUBLISHED, ARCHIVED) của khóa học.";
  submitBtn.textContent = "Lưu thay đổi";
  cancelBtn.hidden = false;
  resetBtn.hidden = true;
  hideAdminMessage();
  if (typeof formSection.scrollIntoView === "function") {
    formSection.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  titleInput.focus();
}

function renderPagination(pagination) {
  if (!pagination || pagination.pages <= 1) {
    paginationNav.hidden = true;
    return;
  }
  paginationNav.hidden = false;
  pageInfo.textContent = `Trang ${pagination.page} / ${pagination.pages}`;
  prevBtn.disabled = pagination.page <= 1;
  nextBtn.disabled = pagination.page >= pagination.pages;
}

function createCourseRow(course) {
  const tr = document.createElement("tr");

  const infoTd = document.createElement("td");
  infoTd.dataset.label = "Khóa học";
  const titleEl = document.createElement("div");
  titleEl.className = "admin-course-title";
  titleEl.textContent = course.title;
  const descEl = document.createElement("p");
  descEl.className = "admin-course-desc";
  descEl.textContent = course.description || "Chưa có mô tả.";
  infoTd.appendChild(titleEl);
  infoTd.appendChild(descEl);

  const priceTd = document.createElement("td");
  priceTd.dataset.label = "Giá";
  priceTd.textContent = formatPrice(course.price);

  const statusTd = document.createElement("td");
  statusTd.dataset.label = "Trạng thái";
  const statusInfo = getCourseStatusInfo(course.status);
  const badge = document.createElement("span");
  badge.className = statusInfo.className;
  badge.textContent = statusInfo.label;
  statusTd.appendChild(badge);

  const createdTd = document.createElement("td");
  createdTd.dataset.label = "Ngày tạo";
  createdTd.textContent = formatDateTime(course.created_at);

  const actionsTd = document.createElement("td");
  actionsTd.dataset.label = "Thao tác";
  const actionsWrap = document.createElement("div");
  actionsWrap.className = "admin-row-actions";

  const editBtn = document.createElement("button");
  editBtn.type = "button";
  editBtn.className = "btn btn-secondary btn-sm";
  editBtn.textContent = "Chỉnh sửa";
  editBtn.addEventListener("click", () => startEditCourse(course));
  actionsWrap.appendChild(editBtn);

  // Chỉ hiển thị nút Lưu trữ đối với khóa học chưa ARCHIVED.
  if (course.status !== "ARCHIVED") {
    const archiveBtn = document.createElement("button");
    archiveBtn.type = "button";
    archiveBtn.className = "btn btn-danger-outline btn-sm";
    archiveBtn.textContent = archivingCourseId === course.id ? "Đang lưu trữ..." : "Lưu trữ";
    archiveBtn.disabled = archivingCourseId === course.id;
    archiveBtn.addEventListener("click", () => handleArchiveCourse(course, archiveBtn));
    actionsWrap.appendChild(archiveBtn);
  }

  actionsTd.appendChild(actionsWrap);

  tr.appendChild(infoTd);
  tr.appendChild(priceTd);
  tr.appendChild(statusTd);
  tr.appendChild(createdTd);
  tr.appendChild(actionsTd);
  return tr;
}

async function loadAdminCourses() {
  if (!currentAuthUser || currentAuthUser.role !== "ADMIN") {
    return;
  }

  const token = getStoredToken();
  if (!token) {
    handleUnauthorizedSession("Vui lòng đăng nhập bằng tài khoản quản trị.");
    return;
  }

  listRequestSeq += 1;
  if (activeListController) {
    activeListController.abort();
    activeListController = null;
  }

  const requestId = listRequestSeq;
  const requestAuthVersion = authVersion;
  const requestToken = token;
  const requestUserId = currentAuthUser.id;
  const controller = new AbortController();
  activeListController = controller;

  coursesTbody.replaceChildren();
  coursesSummary.textContent = "";
  showListState("Đang tải danh sách khóa học...");

  try {
    const params = new URLSearchParams({
      page: String(currentPage),
      per_page: String(ADMIN_COURSES_PER_PAGE),
    });

    const response = await fetch(`${API_BASE_URL}/api/admin/courses?${params.toString()}`, {
      method: "GET",
      headers: {
        Accept: "application/json",
        Authorization: `Bearer ${requestToken}`,
      },
      signal: controller.signal,
    });

    if (!isCurrentListRequest(requestId, requestAuthVersion, requestToken, requestUserId)) {
      return;
    }

    const data = await response.json().catch(() => ({}));

    if (!isCurrentListRequest(requestId, requestAuthVersion, requestToken, requestUserId)) {
      return;
    }

    if (response.status === 401) {
      handleUnauthorizedSession(
        data.error || "Phiên đăng nhập không hợp lệ hoặc đã hết hạn. Vui lòng đăng nhập lại."
      );
      return;
    }

    if (response.status === 403) {
      showAccessState(data.error || "Trang này chỉ dành cho tài khoản quản trị (ADMIN).", {
        isError: true,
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

    const courses = Array.isArray(data.courses) ? data.courses : [];
    const pagination = data.pagination || {
      page: currentPage,
      per_page: ADMIN_COURSES_PER_PAGE,
      total: 0,
      pages: 0,
    };

    if (courses.length === 0 && currentPage > 1 && pagination.pages >= 1) {
      currentPage = pagination.pages;
      loadAdminCourses();
      return;
    }

    if (courses.length === 0) {
      coursesSummary.textContent = "0 khóa học";
      showListState("Chưa có khóa học nào. Hãy tạo khóa học đầu tiên ở biểu mẫu phía trên.");
      return;
    }

    coursesSummary.textContent = `Tổng cộng ${pagination.total} khóa học (bao gồm Nháp, Đã xuất bản và Đã lưu trữ).`;
    listStateBox.hidden = true;
    tableWrap.hidden = false;
    coursesTbody.replaceChildren();
    for (const course of courses) {
      coursesTbody.appendChild(createCourseRow(course));
    }
    renderPagination(pagination);
  } catch (error) {
    if (error && error.name === "AbortError") {
      return;
    }
    if (!isCurrentListRequest(requestId, requestAuthVersion, requestToken, requestUserId)) {
      return;
    }
    showListState(
      "Không thể tải danh sách khóa học. Vui lòng kiểm tra kết nối tới Backend và thử lại.",
      { isError: true, showRetry: true }
    );
    console.error("Lỗi khi gọi GET /api/admin/courses:", error);
  } finally {
    if (activeListController === controller) {
      activeListController = null;
    }
  }
}

function validateAndBuildPayload(isEdit) {
  const title = titleInput.value.trim();
  if (!title) {
    return { error: "Vui lòng nhập tên khóa học." };
  }
  if (title.length > COURSE_TITLE_MAX_LENGTH) {
    return { error: `Tên khóa học không được vượt quá ${COURSE_TITLE_MAX_LENGTH} ký tự.` };
  }

  const description = descriptionInput.value.trim();

  const rawThumbnail = thumbnailInput.value.trim();
  if (rawThumbnail.length > COURSE_THUMBNAIL_MAX_LENGTH) {
    return {
      error: `Đường dẫn ảnh bìa không được vượt quá ${COURSE_THUMBNAIL_MAX_LENGTH} ký tự.`,
    };
  }
  const thumbnail = rawThumbnail || null;

  const rawPrice = priceInput.value.trim();
  let price = 0;
  if (rawPrice === "") {
    if (isEdit) {
      return { error: "Vui lòng nhập giá khóa học hợp lệ (tối thiểu 0)." };
    }
    price = 0;
  } else {
    price = Number(rawPrice);
    if (!Number.isFinite(price) || price < 0 || price > COURSE_MAX_PRICE) {
      return { error: "Giá khóa học phải là số hợp lệ từ 0 đến 9.999.999.999,99." };
    }
    price = Math.round(price * 100) / 100;
  }

  const payload = { title, description, thumbnail, price };

  if (isEdit) {
    const status = statusSelect.value;
    if (!["DRAFT", "PUBLISHED", "ARCHIVED"].includes(status)) {
      return { error: "Trạng thái khóa học không hợp lệ." };
    }
    payload.status = status;
  }

  return { payload };
}

async function handleCourseFormSubmit(event) {
  event.preventDefault();
  if (isSubmitting || !currentAuthUser || currentAuthUser.role !== "ADMIN") {
    return;
  }

  hideAdminMessage();
  const isEdit = editingCourseId !== null;
  const { payload, error: validationError } = validateAndBuildPayload(isEdit);
  if (validationError) {
    showAdminMessage(validationError, "error");
    return;
  }

  const token = getStoredToken();
  if (!token) {
    handleUnauthorizedSession("Vui lòng đăng nhập lại bằng tài khoản quản trị.");
    return;
  }

  const requestAuthVersion = authVersion;
  const requestToken = token;
  const requestUserId = currentAuthUser.id;
  const targetCourseId = editingCourseId;
  const controller = new AbortController();
  activeActionController = controller;

  isSubmitting = true;
  submitBtn.disabled = true;
  submitBtn.textContent = isEdit ? "Đang lưu..." : "Đang tạo...";

  const url = isEdit
    ? `${API_BASE_URL}/api/admin/courses/${targetCourseId}`
    : `${API_BASE_URL}/api/admin/courses`;
  const method = isEdit ? "PUT" : "POST";

  try {
    const response = await fetch(url, {
      method,
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        Authorization: `Bearer ${requestToken}`,
      },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });

    if (!isSameAdminContext(requestAuthVersion, requestToken, requestUserId)) {
      return;
    }

    const data = await response.json().catch(() => ({}));

    if (!isSameAdminContext(requestAuthVersion, requestToken, requestUserId)) {
      return;
    }

    if (response.status === 401) {
      handleUnauthorizedSession(
        data.error || "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."
      );
      return;
    }

    if (response.status === 403 || response.status === 400 || response.status === 404) {
      showAdminMessage(data.error || "Không thể lưu khóa học. Vui lòng kiểm tra dữ liệu.", "error");
      return;
    }

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }

    const successMsg = isEdit
      ? data.message || "Cập nhật khóa học thành công."
      : data.message || "Tạo khóa học thành công (trạng thái DRAFT).";

    resetCourseForm();
    if (!isEdit) {
      currentPage = 1;
    }
    showAdminMessage(successMsg, "success");
    loadAdminCourses();
  } catch (error) {
    if (error && error.name === "AbortError") {
      return;
    }
    if (!isSameAdminContext(requestAuthVersion, requestToken, requestUserId)) {
      return;
    }
    showAdminMessage(
      "Không thể kết nối tới Backend để lưu khóa học. Vui lòng thử lại.",
      "error"
    );
    console.error("Lỗi khi lưu khóa học:", error);
  } finally {
    if (activeActionController === controller) {
      activeActionController = null;
    }
    if (isSameAdminContext(requestAuthVersion, requestToken, requestUserId)) {
      isSubmitting = false;
      submitBtn.disabled = false;
      submitBtn.textContent = editingCourseId !== null ? "Lưu thay đổi" : "Tạo khóa học";
    }
  }
}

async function handleArchiveCourse(course, button) {
  if (archivingCourseId !== null || !currentAuthUser || currentAuthUser.role !== "ADMIN") {
    return;
  }

  const confirmed = window.confirm(
    `Bạn có chắc muốn lưu trữ khóa học "${course.title}"?\nKhóa học sẽ được chuyển sang trạng thái ARCHIVED và không bị xóa dữ liệu.`
  );
  if (!confirmed) {
    return;
  }

  const token = getStoredToken();
  if (!token) {
    handleUnauthorizedSession("Vui lòng đăng nhập lại bằng tài khoản quản trị.");
    return;
  }

  const requestAuthVersion = authVersion;
  const requestToken = token;
  const requestUserId = currentAuthUser.id;
  const controller = new AbortController();
  activeActionController = controller;

  archivingCourseId = course.id;
  button.disabled = true;
  button.textContent = "Đang lưu trữ...";
  hideAdminMessage();

  try {
    const response = await fetch(`${API_BASE_URL}/api/admin/courses/${course.id}`, {
      method: "DELETE",
      headers: {
        Accept: "application/json",
        Authorization: `Bearer ${requestToken}`,
      },
      signal: controller.signal,
    });

    if (!isSameAdminContext(requestAuthVersion, requestToken, requestUserId)) {
      return;
    }

    const data = await response.json().catch(() => ({}));

    if (!isSameAdminContext(requestAuthVersion, requestToken, requestUserId)) {
      return;
    }

    if (response.status === 401) {
      handleUnauthorizedSession(
        data.error || "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."
      );
      return;
    }

    if (response.status === 403 || response.status === 404) {
      showAdminMessage(data.error || "Không thể lưu trữ khóa học.", "error");
      return;
    }

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }

    if (editingCourseId === course.id) {
      resetCourseForm();
    }
    showAdminMessage(data.message || "Đã ẩn khóa học thành công.", "success");
    archivingCourseId = null;
    loadAdminCourses();
  } catch (error) {
    if (error && error.name === "AbortError") {
      return;
    }
    if (!isSameAdminContext(requestAuthVersion, requestToken, requestUserId)) {
      return;
    }
    showAdminMessage(
      "Không thể kết nối tới Backend để lưu trữ khóa học. Vui lòng thử lại.",
      "error"
    );
    console.error("Lỗi khi gọi DELETE /api/admin/courses/<id>:", error);
  } finally {
    if (activeActionController === controller) {
      activeActionController = null;
    }
    if (isSameAdminContext(requestAuthVersion, requestToken, requestUserId)) {
      archivingCourseId = null;
      if (button.isConnected) {
        button.disabled = false;
        button.textContent = "Lưu trữ";
      }
    }
  }
}

function handleAuthStateForAdmin(authState) {
  authVersion += 1;
  invalidateAdminRequests();
  isSubmitting = false;
  archivingCourseId = null;
  submitBtn.disabled = false;

  const user = authState ? authState.user : null;
  currentAuthUser = user;

  if (!user) {
    showAccessState("Vui lòng đăng nhập bằng tài khoản quản trị (ADMIN) để quản lý khóa học.", {
      actionLink: { href: "./login.html", label: "Đăng nhập" },
    });
    return;
  }

  if (user.role !== "ADMIN") {
    showAccessState("Trang này chỉ dành cho tài khoản quản trị (ADMIN).", {
      isError: true,
      actionLink: {
        href: "../index.html",
        label: "Về danh sách khóa học",
        className: "btn btn-secondary btn-sm",
      },
    });
    return;
  }

  accessStateBox.hidden = true;
  adminWorkspace.hidden = false;
  currentPage = 1;
  resetCourseForm();
  loadAdminCourses();
}

document.addEventListener("slearning:auth-changed", (event) => {
  handleAuthStateForAdmin(event.detail);
});

document.addEventListener("DOMContentLoaded", () => {
  courseForm.addEventListener("submit", handleCourseFormSubmit);
  cancelBtn.addEventListener("click", () => {
    resetCourseForm();
    hideAdminMessage();
  });
  resetBtn.addEventListener("click", () => {
    resetCourseForm();
    hideAdminMessage();
  });
  reloadBtn.addEventListener("click", loadAdminCourses);
  retryBtn.addEventListener("click", loadAdminCourses);

  prevBtn.addEventListener("click", () => {
    if (currentPage > 1) {
      currentPage -= 1;
      loadAdminCourses();
    }
  });
  nextBtn.addEventListener("click", () => {
    currentPage += 1;
    loadAdminCourses();
  });

  if (window.SLEARNING_AUTH_STATE) {
    handleAuthStateForAdmin(window.SLEARNING_AUTH_STATE);
  }
});
