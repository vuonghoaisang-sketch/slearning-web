// Địa chỉ Backend REST API dùng trong môi trường phát triển cục bộ.
// Có thể thay đổi thông qua window.SLEARNING_API_BASE_URL khi triển khai.
const API_BASE_URL = window.SLEARNING_API_BASE_URL || "http://127.0.0.1:5000";

function setBadge(element, label, stateClass) {
  element.textContent = label;
  element.className = `badge ${stateClass}`;
}

async function checkBackendHealth() {
  const badge = document.getElementById("health-badge");
  const apiUrlEl = document.getElementById("api-url");
  const serviceStatusEl = document.getElementById("service-status");
  const dbStatusEl = document.getElementById("db-status");
  const versionEl = document.getElementById("api-version");

  const healthUrl = `${API_BASE_URL}/api/health`;
  apiUrlEl.textContent = healthUrl;
  setBadge(badge, "Đang kiểm tra...", "badge-loading");

  try {
    const response = await fetch(healthUrl, {
      method: "GET",
      headers: { Accept: "application/json" },
    });

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }

    const data = await response.json();
    // Dùng textContent thay vì innerHTML để tránh rủi ro XSS.
    serviceStatusEl.textContent = `${data.status} (${data.environment})`;
    dbStatusEl.textContent =
      data.database === "connected" ? "Đã kết nối" : "Chưa kết nối";
    versionEl.textContent = data.version || "—";

    if (data.database === "connected") {
      setBadge(badge, "Hoạt động tốt", "badge-ok");
    } else {
      setBadge(badge, "API chạy (DB chưa sẵn sàng)", "badge-loading");
    }
  } catch (error) {
    serviceStatusEl.textContent = "Không kết nối được Backend";
    dbStatusEl.textContent = "Chưa xác định";
    versionEl.textContent = "—";
    setBadge(badge, "Mất kết nối", "badge-error");
    console.error("Lỗi khi gọi /api/health:", error);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const button = document.getElementById("check-health-btn");
  if (button) {
    button.addEventListener("click", checkBackendHealth);
  }
  checkBackendHealth();
});
