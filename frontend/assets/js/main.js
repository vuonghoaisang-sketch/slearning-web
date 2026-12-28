// Cấu hình dùng chung cho Frontend Slearning Web.
// Có thể ghi đè địa chỉ Backend qua `window.SLEARNING_API_BASE_URL` trước khi nạp file này.
const API_BASE_URL = (window.SLEARNING_API_BASE_URL || "http://127.0.0.1:5000").replace(
  /\/+$/,
  ""
);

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
