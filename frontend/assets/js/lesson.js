// Xử lý trang học bài (GET /api/lessons/<lesson_id>)
// và đánh dấu hoàn thành bài học (POST /api/lessons/<lesson_id>/complete).
const backToCourseLink = document.getElementById("back-to-course-link");
const lessonStateBox = document.getElementById("lesson-state");
const lessonStateMessage = document.getElementById("lesson-state-message");
const lessonStateActions = document.getElementById("lesson-state-actions");
const lessonContentCard = document.getElementById("lesson-content-card");
const lessonPosition = document.getElementById("lesson-position");
const lessonStatusBadge = document.getElementById("lesson-status-badge");
const lessonTitle = document.getElementById("lesson-title");
const lessonVideoSection = document.getElementById("lesson-video-section");
const lessonVideoContainer = document.getElementById("lesson-video-container");
const lessonBody = document.getElementById("lesson-body");
const lessonCompletedInfo = document.getElementById("lesson-completed-info");
const completeLessonBtn = document.getElementById("complete-lesson-btn");
const completeMessage = document.getElementById("complete-message");

let currentLessonId = null;
let currentAuthUser = null;
let authVersion = 0;
let lessonRequestSeq = 0;
let activeLessonController = null;
let activeCompleteController = null;
let isLessonCompleted = false;
let isCompleting = false;

function invalidatePendingRequests() {
  lessonRequestSeq += 1;
  if (activeLessonController) {
    activeLessonController.abort();
    activeLessonController = null;
  }
  if (activeCompleteController) {
    activeCompleteController.abort();
    activeCompleteController = null;
  }
}

function isSameAuthContext(requestAuthVersion, requestToken, requestUserId) {
  if (requestAuthVersion !== authVersion) {
    return false;
  }
  if (getStoredToken() !== requestToken) {
    return false;
  }
  if (
    !currentAuthUser ||
    currentAuthUser.id !== requestUserId ||
    currentAuthUser.role !== "USER"
  ) {
    return false;
  }
  return true;
}

function isCurrentLessonRequest(requestId, requestAuthVersion, requestToken, requestUserId) {
  return (
    requestId === lessonRequestSeq &&
    isSameAuthContext(requestAuthVersion, requestToken, requestUserId)
  );
}

function getLessonIdFromUrl() {
  const params = new URLSearchParams(window.location.search);
  const rawId = params.get("id") || "";
  if (!/^\d+$/.test(rawId)) {
    return null;
  }
  const parsed = Number.parseInt(rawId, 10);
  return parsed >= 1 ? parsed : null;
}

function parseSafeHttpUrl(rawUrl) {
  if (typeof rawUrl !== "string" || rawUrl.trim() === "") {
    return null;
  }
  try {
    const parsed = new URL(rawUrl.trim());
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed;
    }
    return null;
  } catch {
    return null;
  }
}

function getYouTubeVideoId(url) {
  const host = url.hostname.replace(/^www\./, "").toLowerCase();
  let videoId = "";

  if (host === "youtu.be") {
    videoId = url.pathname.replace(/^\/+/, "").split("/")[0] || "";
  } else if (host === "youtube.com" || host === "m.youtube.com") {
    if (url.pathname === "/watch") {
      videoId = url.searchParams.get("v") || "";
    } else if (url.pathname.startsWith("/embed/")) {
      videoId = url.pathname.split("/")[2] || "";
    }
  }

  return /^[A-Za-z0-9_-]{6,20}$/.test(videoId) ? videoId : null;
}

function clearLessonCardContent() {
  lessonContentCard.hidden = true;
  document.title = "Học bài - Slearning";
  lessonPosition.textContent = "";
  lessonTitle.textContent = "";
  lessonBody.textContent = "";
  lessonVideoSection.hidden = true;
  lessonVideoContainer.replaceChildren();
  hideCompleteMessage();
}

function showLessonState(message, { isError = false, actionLink = null, showRetry = false } = {}) {
  clearLessonCardContent();
  lessonStateActions.replaceChildren();
  lessonStateBox.hidden = false;
  lessonStateBox.className = isError ? "state-box state-error" : "state-box";
  lessonStateMessage.textContent = message;

  if (actionLink) {
    const link = document.createElement("a");
    link.className = actionLink.className || "btn btn-primary btn-sm";
    link.href = actionLink.href;
    link.textContent = actionLink.label;
    lessonStateActions.appendChild(link);
  }

  if (showRetry) {
    const retryBtn = document.createElement("button");
    retryBtn.type = "button";
    retryBtn.className = "btn btn-secondary btn-sm";
    retryBtn.textContent = "Thử lại";
    retryBtn.addEventListener("click", loadLesson);
    lessonStateActions.appendChild(retryBtn);
  }
}

function showCompleteMessage(message, variant) {
  completeMessage.hidden = false;
  completeMessage.textContent = message;
  completeMessage.className = "state-box auth-message";
  if (variant === "error") {
    completeMessage.classList.add("state-error");
  } else if (variant === "success") {
    completeMessage.classList.add("state-success");
  }
}

function hideCompleteMessage() {
  completeMessage.hidden = true;
  completeMessage.textContent = "";
  completeMessage.className = "state-box auth-message";
}

function renderVideo(rawVideoUrl, titleText) {
  lessonVideoContainer.replaceChildren();
  const parsedUrl = parseSafeHttpUrl(rawVideoUrl);

  if (!parsedUrl) {
    lessonVideoSection.hidden = true;
    return;
  }

  lessonVideoSection.hidden = false;
  const youtubeId = getYouTubeVideoId(parsedUrl);
  const lowerPath = parsedUrl.pathname.toLowerCase();

  if (youtubeId) {
    const wrapper = document.createElement("div");
    wrapper.className = "lesson-video-wrapper";

    const iframe = document.createElement("iframe");
    iframe.src = `https://www.youtube.com/embed/${encodeURIComponent(youtubeId)}`;
    iframe.title = `Video bài học: ${titleText}`;
    iframe.loading = "lazy";
    iframe.referrerPolicy = "strict-origin-when-cross-origin";
    iframe.allowFullscreen = true;
    iframe.setAttribute(
      "allow",
      "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
    );

    wrapper.appendChild(iframe);
    lessonVideoContainer.appendChild(wrapper);

    const externalLink = document.createElement("a");
    externalLink.className = "lesson-video-link";
    externalLink.href = parsedUrl.href;
    externalLink.target = "_blank";
    externalLink.rel = "noopener noreferrer";
    externalLink.textContent = "Mở video trên tab mới";
    lessonVideoContainer.appendChild(externalLink);
    return;
  }

  if (lowerPath.endsWith(".mp4") || lowerPath.endsWith(".webm") || lowerPath.endsWith(".ogg")) {
    const video = document.createElement("video");
    video.className = "lesson-video";
    video.controls = true;
    video.preload = "metadata";
    video.src = parsedUrl.href;
    lessonVideoContainer.appendChild(video);
    return;
  }

  const link = document.createElement("a");
  link.className = "btn btn-secondary btn-sm";
  link.href = parsedUrl.href;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  link.textContent = "Mở video bài học";
  lessonVideoContainer.appendChild(link);
}

function renderCompletionState(completed, completedAt) {
  isLessonCompleted = Boolean(completed);

  if (isLessonCompleted) {
    lessonStatusBadge.className = "lesson-status-badge status-complete";
    lessonStatusBadge.textContent = "Đã hoàn thành";

    if (completedAt) {
      lessonCompletedInfo.textContent = `Đã hoàn thành lúc ${formatDateTime(completedAt)}.`;
    } else {
      lessonCompletedInfo.textContent = "Bạn đã hoàn thành bài học này.";
    }

    completeLessonBtn.disabled = true;
    completeLessonBtn.textContent = "Đã hoàn thành";
    return;
  }

  lessonStatusBadge.className = "lesson-status-badge status-incomplete";
  lessonStatusBadge.textContent = "Chưa hoàn thành";
  lessonCompletedInfo.textContent = "Bạn chưa hoàn thành bài học này.";
  completeLessonBtn.disabled = false;
  completeLessonBtn.textContent = "Đánh dấu đã hoàn thành";
}

async function handleCompleteLesson() {
  if (
    isCompleting ||
    isLessonCompleted ||
    currentLessonId === null ||
    !currentAuthUser ||
    currentAuthUser.role !== "USER"
  ) {
    return;
  }

  const token = getStoredToken();
  if (!token) {
    currentAuthUser = null;
    authVersion += 1;
    invalidatePendingRequests();
    clearAuth();
    renderAuthNav(null);
    showLessonState("Vui lòng đăng nhập bằng tài khoản học viên để học bài.", {
      actionLink: { href: "./login.html", label: "Đăng nhập" },
    });
    return;
  }

  const requestAuthVersion = authVersion;
  const requestToken = token;
  const requestUserId = currentAuthUser.id;
  const requestLessonId = currentLessonId;
  const controller = new AbortController();
  activeCompleteController = controller;

  isCompleting = true;
  completeLessonBtn.disabled = true;
  completeLessonBtn.textContent = "Đang lưu tiến độ...";
  hideCompleteMessage();

  try {
    const response = await fetch(`${API_BASE_URL}/api/lessons/${requestLessonId}/complete`, {
      method: "POST",
      headers: {
        Accept: "application/json",
        Authorization: `Bearer ${requestToken}`,
      },
      signal: controller.signal,
    });

    if (
      currentLessonId !== requestLessonId ||
      !isSameAuthContext(requestAuthVersion, requestToken, requestUserId)
    ) {
      return;
    }

    const data = await response.json().catch(() => ({}));

    if (
      currentLessonId !== requestLessonId ||
      !isSameAuthContext(requestAuthVersion, requestToken, requestUserId)
    ) {
      return;
    }

    if (response.status === 401) {
      currentAuthUser = null;
      authVersion += 1;
      invalidatePendingRequests();
      clearAuth();
      renderAuthNav(null);
      showLessonState("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", {
        isError: true,
        actionLink: { href: "./login.html", label: "Đăng nhập lại" },
      });
      return;
    }

    if (response.status === 403) {
      showCompleteMessage(
        data.error || "Bạn không có quyền đánh dấu hoàn thành bài học này.",
        "error"
      );
      return;
    }

    if (response.status === 404) {
      showCompleteMessage(data.error || "Không tìm thấy bài học.", "error");
      return;
    }

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }

    renderCompletionState(true, null);
    showCompleteMessage(data.message || "Bài học đã được đánh dấu hoàn thành.", "success");
  } catch (error) {
    if (error && error.name === "AbortError") {
      return;
    }
    if (
      currentLessonId !== requestLessonId ||
      !isSameAuthContext(requestAuthVersion, requestToken, requestUserId)
    ) {
      return;
    }
    showCompleteMessage(
      "Không thể kết nối tới Backend để lưu tiến độ học tập. Vui lòng thử lại.",
      "error"
    );
    console.error("Lỗi khi gọi POST /api/lessons/<id>/complete:", error);
  } finally {
    if (activeCompleteController === controller) {
      activeCompleteController = null;
    }
    if (
      currentLessonId === requestLessonId &&
      isSameAuthContext(requestAuthVersion, requestToken, requestUserId)
    ) {
      isCompleting = false;
      if (!isLessonCompleted && !lessonContentCard.hidden) {
        completeLessonBtn.disabled = false;
        completeLessonBtn.textContent = "Đánh dấu đã hoàn thành";
      }
    }
  }
}

async function loadLesson() {
  invalidatePendingRequests();

  const lessonId = getLessonIdFromUrl();
  currentLessonId = lessonId;

  if (lessonId === null) {
    backToCourseLink.href = "../index.html";
    backToCourseLink.textContent = "← Quay lại danh sách khóa học";
    showLessonState("Đường dẫn bài học không hợp lệ.", {
      isError: true,
      actionLink: {
        href: "../index.html",
        label: "Về danh sách khóa học",
        className: "btn btn-secondary btn-sm",
      },
    });
    return;
  }

  const token = getStoredToken();
  if (!token || !currentAuthUser || currentAuthUser.role !== "USER") {
    showLessonState("Vui lòng đăng nhập bằng tài khoản học viên để học bài.", {
      actionLink: { href: "./login.html", label: "Đăng nhập" },
    });
    return;
  }

  // Lưu lại mã request và thông tin tài khoản tại thời điểm gửi để bỏ qua response cũ.
  const requestId = lessonRequestSeq;
  const requestAuthVersion = authVersion;
  const requestToken = token;
  const requestUserId = currentAuthUser.id;
  const controller = new AbortController();
  activeLessonController = controller;

  showLessonState("Đang tải nội dung bài học...");

  try {
    const response = await fetch(`${API_BASE_URL}/api/lessons/${lessonId}`, {
      method: "GET",
      headers: {
        Accept: "application/json",
        Authorization: `Bearer ${requestToken}`,
      },
      signal: controller.signal,
    });

    if (!isCurrentLessonRequest(requestId, requestAuthVersion, requestToken, requestUserId)) {
      return;
    }

    const data = await response.json().catch(() => ({}));

    if (!isCurrentLessonRequest(requestId, requestAuthVersion, requestToken, requestUserId)) {
      return;
    }

    if (response.status === 401) {
      currentAuthUser = null;
      authVersion += 1;
      invalidatePendingRequests();
      clearAuth();
      renderAuthNav(null);
      showLessonState("Phiên đăng nhập không hợp lệ hoặc đã hết hạn. Vui lòng đăng nhập lại.", {
        isError: true,
        actionLink: { href: "./login.html", label: "Đăng nhập lại" },
      });
      return;
    }

    if (response.status === 403) {
      showLessonState(
        data.error || "Bạn chưa đăng ký khóa học chứa bài học này.",
        {
          isError: true,
          actionLink: {
            href: "../index.html",
            label: "Về danh sách khóa học",
            className: "btn btn-secondary btn-sm",
          },
        }
      );
      return;
    }

    if (response.status === 404) {
      showLessonState(data.error || "Không tìm thấy bài học.", {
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

    const lesson = data.lesson;
    if (!lesson || typeof lesson !== "object") {
      throw new Error("Thiếu dữ liệu lesson trong phản hồi.");
    }

    document.title = `${lesson.title} - Slearning`;
    backToCourseLink.href = `./course-detail.html?id=${encodeURIComponent(lesson.course_id)}`;
    backToCourseLink.textContent = "← Quay lại khóa học";

    lessonPosition.textContent = `Bài ${lesson.position}`;
    lessonTitle.textContent = lesson.title;
    lessonBody.textContent = lesson.content || "Bài học này chưa có nội dung văn bản.";
    renderVideo(lesson.video_url, lesson.title);
    renderCompletionState(lesson.is_completed, lesson.completed_at);

    lessonStateBox.hidden = true;
    lessonContentCard.hidden = false;
  } catch (error) {
    if (error && error.name === "AbortError") {
      return;
    }
    if (!isCurrentLessonRequest(requestId, requestAuthVersion, requestToken, requestUserId)) {
      return;
    }
    showLessonState(
      "Không thể tải nội dung bài học. Vui lòng kiểm tra kết nối tới Backend và thử lại.",
      { isError: true, showRetry: true }
    );
    console.error("Lỗi khi gọi GET /api/lessons/<id>:", error);
  } finally {
    if (activeLessonController === controller) {
      activeLessonController = null;
    }
  }
}

function handleAuthStateForLesson(authState) {
  authVersion += 1;
  invalidatePendingRequests();
  isCompleting = false;
  isLessonCompleted = false;
  currentLessonId = null;

  const user = authState ? authState.user : null;
  currentAuthUser = user;

  if (!user) {
    showLessonState("Vui lòng đăng nhập bằng tài khoản học viên để học bài.", {
      actionLink: { href: "./login.html", label: "Đăng nhập" },
    });
    return;
  }

  if (user.role === "ADMIN") {
    showLessonState("Tài khoản quản trị không sử dụng trang học bài dành cho học viên.", {
      actionLink: {
        href: "../index.html",
        label: "Về danh sách khóa học",
        className: "btn btn-secondary btn-sm",
      },
    });
    return;
  }

  loadLesson();
}

document.addEventListener("slearning:auth-changed", (event) => {
  handleAuthStateForLesson(event.detail);
});

document.addEventListener("DOMContentLoaded", () => {
  completeLessonBtn.addEventListener("click", handleCompleteLesson);
  if (window.SLEARNING_AUTH_STATE) {
    handleAuthStateForLesson(window.SLEARNING_AUTH_STATE);
  }
});
