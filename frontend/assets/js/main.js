// Cấu hình và tiện ích dùng chung cho Frontend Slearning Web.
// Có thể ghi đè địa chỉ Backend qua `window.SLEARNING_API_BASE_URL` trước khi nạp file này.
const API_BASE_URL = (window.SLEARNING_API_BASE_URL || "http://127.0.0.1:5000").replace(
  /\/+$/,
  ""
);

const TOKEN_STORAGE_KEY = "slearning_access_token";
const USER_STORAGE_KEY = "slearning_current_user";

function formatPrice(price) {
  const numericPrice = Number(price);
  if (!Number.isFinite(numericPrice) || numericPrice <= 0) {
    return "Miễn phí";
  }
  return `${numericPrice.toLocaleString("vi-VN")} đ`;
}

function isSafeImageUrl(rawUrl) {
  if (typeof rawUrl !== "string" || rawUrl.trim() === "") {
    return false;
  }
  try {
    const parsed = new URL(rawUrl.trim());
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

function fillThumbnail(container, thumbnailUrl, courseTitle) {
  container.replaceChildren();

  if (!isSafeImageUrl(thumbnailUrl)) {
    const placeholder = document.createElement("span");
    placeholder.textContent = "Chưa có ảnh";
    container.appendChild(placeholder);
    return;
  }

  const img = document.createElement("img");
  img.src = thumbnailUrl.trim();
  img.alt = `Ảnh bìa khóa học ${courseTitle}`;
  img.loading = "lazy";
  img.addEventListener("error", () => {
    container.replaceChildren();
    const fallback = document.createElement("span");
    fallback.textContent = "Không tải được ảnh";
    container.appendChild(fallback);
  });
  container.appendChild(img);
}

function getStoredToken() {
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

function getStoredUser() {
  const raw = window.localStorage.getItem(USER_STORAGE_KEY);
  if (!raw) {
    return null;
  }
  try {
    const parsed = JSON.parse(raw);
    if (parsed && typeof parsed === "object" && typeof parsed.username === "string") {
      return parsed;
    }
    return null;
  } catch {
    return null;
  }
}

function saveAuth(token, user) {
  window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  if (user && typeof user === "object") {
    window.localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(user));
  }
}

function clearAuth() {
  window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  window.localStorage.removeItem(USER_STORAGE_KEY);
}

// Kiểm tra token hiện tại bằng GET /api/auth/me.
// Trả về { status: "ok", user }, { status: "unauthorized" }, { status: "none" } hoặc { status: "error" }.
async function verifyStoredSession() {
  const token = getStoredToken();
  if (!token) {
    clearAuth();
    return { status: "none", user: null };
  }

  try {
    const response = await fetch(`${API_BASE_URL}/api/auth/me`, {
      method: "GET",
      headers: {
        Accept: "application/json",
        Authorization: `Bearer ${token}`,
      },
    });

    if (response.status === 401) {
      clearAuth();
      return { status: "unauthorized", user: null };
    }

    if (!response.ok) {
      return { status: "error", user: getStoredUser() };
    }

    const data = await response.json();
    if (!data || !data.user || typeof data.user !== "object") {
      clearAuth();
      return { status: "unauthorized", user: null };
    }

    saveAuth(token, data.user);
    return { status: "ok", user: data.user };
  } catch (error) {
    console.error("Không thể kiểm tra phiên đăng nhập qua /api/auth/me:", error);
    // Không xóa token khi chỉ bị lỗi mạng tạm thời; giao diện vẫn hoạt động bình thường.
    return { status: "error", user: getStoredUser() };
  }
}

function getRoleLabel(role) {
  return role === "ADMIN" ? "Quản trị" : "Học viên";
}

function formatDateTime(isoString) {
  if (!isoString) {
    return "—";
  }
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) {
    return "—";
  }
  return date.toLocaleString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function notifyAuthChanged(user, status) {
  window.SLEARNING_AUTH_STATE = { user, status };
  document.dispatchEvent(
    new CustomEvent("slearning:auth-changed", { detail: { user, status } })
  );
}

function renderAuthNav(user) {
  const navContainer = document.getElementById("auth-nav");
  if (!navContainer) {
    return;
  }

  const basePrefix = navContainer.dataset.basePrefix || "./";
  navContainer.replaceChildren();

  if (!user) {
    const loginLink = document.createElement("a");
    loginLink.className = "btn btn-secondary btn-sm";
    loginLink.href = `${basePrefix}pages/login.html`;
    loginLink.textContent = "Đăng nhập";

    const registerLink = document.createElement("a");
    registerLink.className = "btn btn-primary btn-sm";
    registerLink.href = `${basePrefix}pages/register.html`;
    registerLink.textContent = "Đăng ký";

    navContainer.appendChild(loginLink);
    navContainer.appendChild(registerLink);
    return;
  }

  // Chỉ hiển thị liên kết "Khóa học của tôi" cho tài khoản USER.
  if (user.role === "USER") {
    const myCoursesLink = document.createElement("a");
    myCoursesLink.className = "btn btn-secondary btn-sm";
    myCoursesLink.href = `${basePrefix}pages/my-courses.html`;
    myCoursesLink.textContent = "Khóa học của tôi";
    if (window.location.pathname.endsWith("/my-courses.html")) {
      myCoursesLink.setAttribute("aria-current", "page");
    }
    navContainer.appendChild(myCoursesLink);
  }

  // Chỉ hiển thị liên kết "Quản lý khóa học" cho tài khoản ADMIN.
  if (user.role === "ADMIN") {
    const adminCoursesLink = document.createElement("a");
    adminCoursesLink.className = "btn btn-secondary btn-sm";
    adminCoursesLink.href = `${basePrefix}pages/admin-courses.html`;
    adminCoursesLink.textContent = "Quản lý khóa học";
    if (window.location.pathname.endsWith("/admin-courses.html")) {
      adminCoursesLink.setAttribute("aria-current", "page");
    }
    navContainer.appendChild(adminCoursesLink);
  }

  const userChip = document.createElement("span");
  userChip.className = "user-chip";

  const userName = document.createElement("span");
  userName.className = "user-name";
  userName.textContent = user.username;

  const roleBadge = document.createElement("span");
  roleBadge.className = user.role === "ADMIN" ? "role-badge role-admin" : "role-badge role-user";
  roleBadge.textContent = getRoleLabel(user.role);

  userChip.appendChild(userName);
  userChip.appendChild(roleBadge);

  const logoutBtn = document.createElement("button");
  logoutBtn.type = "button";
  logoutBtn.className = "btn btn-secondary btn-sm";
  logoutBtn.textContent = "Đăng xuất";
  logoutBtn.addEventListener("click", () => {
    clearAuth();
    renderAuthNav(null);
    notifyAuthChanged(null, "none");
  });

  navContainer.appendChild(userChip);
  navContainer.appendChild(logoutBtn);
}

async function initAuthHeader() {
  const navContainer = document.getElementById("auth-nav");
  if (!navContainer) {
    return;
  }

  // Hiển thị tạm thông tin cache để tránh nhấp nháy, sau đó xác thực lại với Backend.
  renderAuthNav(getStoredToken() ? getStoredUser() : null);

  const result = await verifyStoredSession();
  if (result.status === "ok" || result.status === "unauthorized" || result.status === "none") {
    renderAuthNav(result.user);
    notifyAuthChanged(result.user, result.status);
  } else {
    // Khi lỗi mạng tạm thời, vẫn phát sự kiện để các trang con dừng trạng thái chờ.
    notifyAuthChanged(result.user, result.status);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initAuthHeader();
});
