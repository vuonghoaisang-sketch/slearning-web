// Xử lý trang đăng ký (POST /api/auth/register) và đăng nhập (POST /api/auth/login).
const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

function showAuthMessage(box, message, variant) {
  box.hidden = false;
  box.textContent = message;
  box.className = "state-box auth-message";
  if (variant === "error") {
    box.classList.add("state-error");
  } else if (variant === "success") {
    box.classList.add("state-success");
  }
}

function hideAuthMessage(box) {
  box.hidden = true;
  box.textContent = "";
  box.className = "state-box auth-message";
}

function setButtonLoading(button, isLoading, loadingText, defaultText) {
  button.disabled = isLoading;
  button.textContent = isLoading ? loadingText : defaultText;
}

function initRegisterForm() {
  const form = document.getElementById("register-form");
  if (!form) {
    return;
  }

  const usernameInput = document.getElementById("register-username");
  const emailInput = document.getElementById("register-email");
  const passwordInput = document.getElementById("register-password");
  const confirmInput = document.getElementById("register-confirm-password");
  const submitBtn = document.getElementById("register-submit-btn");
  const messageBox = document.getElementById("auth-message");
  const afterSuccessLink = document.getElementById("register-success-action");

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    hideAuthMessage(messageBox);
    if (afterSuccessLink) {
      afterSuccessLink.hidden = true;
    }

    const username = usernameInput.value.trim();
    const email = emailInput.value.trim().toLowerCase();
    const password = passwordInput.value;
    const confirmPassword = confirmInput.value;

    if (!username || !email || !password || !confirmPassword) {
      showAuthMessage(messageBox, "Vui lòng nhập đầy đủ thông tin đăng ký.", "error");
      return;
    }
    if (username.length < 3 || username.length > 50) {
      showAuthMessage(messageBox, "Username phải có độ dài từ 3 đến 50 ký tự.", "error");
      return;
    }
    if (!EMAIL_PATTERN.test(email)) {
      showAuthMessage(messageBox, "Email không đúng định dạng.", "error");
      return;
    }
    if (password.length < 8) {
      showAuthMessage(messageBox, "Mật khẩu phải có ít nhất 8 ký tự.", "error");
      return;
    }
    if (password !== confirmPassword) {
      showAuthMessage(messageBox, "Mật khẩu xác nhận không khớp.", "error");
      return;
    }

    setButtonLoading(submitBtn, true, "Đang đăng ký...", "Đăng ký");

    try {
      // Không gửi trường role từ Frontend; Backend luôn tạo tài khoản mặc định là USER.
      const response = await fetch(`${API_BASE_URL}/api/auth/register`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify({ username, email, password }),
      });

      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        showAuthMessage(
          messageBox,
          data.error || "Đăng ký không thành công. Vui lòng thử lại.",
          "error"
        );
        return;
      }

      form.reset();
      showAuthMessage(
        messageBox,
        data.message || "Đăng ký tài khoản thành công. Bạn có thể đăng nhập ngay.",
        "success"
      );
      if (afterSuccessLink) {
        afterSuccessLink.hidden = false;
      }
    } catch (error) {
      showAuthMessage(
        messageBox,
        "Không thể kết nối tới Backend. Vui lòng kiểm tra máy chủ và thử lại.",
        "error"
      );
      console.error("Lỗi khi gọi POST /api/auth/register:", error);
    } finally {
      setButtonLoading(submitBtn, false, "Đang đăng ký...", "Đăng ký");
    }
  });
}

function showLoggedInNotice(noticeBox, user) {
  noticeBox.replaceChildren();

  const text = document.createElement("p");
  text.textContent = `Bạn đang đăng nhập với tài khoản ${user.username} (${getRoleLabel(user.role)}).`;

  const actionLink = document.createElement("a");
  actionLink.className = "btn btn-primary btn-sm";
  actionLink.href = "../index.html";
  actionLink.textContent = "Xem danh sách khóa học";

  noticeBox.appendChild(text);
  noticeBox.appendChild(actionLink);
  noticeBox.hidden = false;
}

function initLoginForm() {
  const form = document.getElementById("login-form");
  if (!form) {
    return;
  }

  const emailInput = document.getElementById("login-email");
  const passwordInput = document.getElementById("login-password");
  const submitBtn = document.getElementById("login-submit-btn");
  const messageBox = document.getElementById("auth-message");
  const noticeBox = document.getElementById("logged-in-notice");

  document.addEventListener("slearning:auth-changed", (event) => {
    const user = event.detail ? event.detail.user : null;
    if (user && noticeBox) {
      showLoggedInNotice(noticeBox, user);
    } else if (noticeBox) {
      noticeBox.hidden = true;
    }
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    hideAuthMessage(messageBox);

    const email = emailInput.value.trim().toLowerCase();
    const password = passwordInput.value;

    if (!email || !password) {
      showAuthMessage(messageBox, "Vui lòng nhập đầy đủ email và mật khẩu.", "error");
      return;
    }

    setButtonLoading(submitBtn, true, "Đang đăng nhập...", "Đăng nhập");

    try {
      const response = await fetch(`${API_BASE_URL}/api/auth/login`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify({ email, password }),
      });

      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        showAuthMessage(
          messageBox,
          data.error || "Đăng nhập không thành công. Vui lòng thử lại.",
          "error"
        );
        return;
      }

      if (!data.access_token) {
        showAuthMessage(messageBox, "Phản hồi đăng nhập thiếu access_token.", "error");
        return;
      }

      // Lưu JWT tạm thời rồi gọi GET /api/auth/me để xác nhận token và lấy hồ sơ mới nhất.
      saveAuth(data.access_token, data.user || null);
      const sessionCheck = await verifyStoredSession();
      if (sessionCheck.status !== "ok" || !sessionCheck.user) {
        clearAuth();
        renderAuthNav(null);
        showAuthMessage(
          messageBox,
          "Không thể xác thực phiên đăng nhập. Vui lòng đăng nhập lại.",
          "error"
        );
        return;
      }

      renderAuthNav(sessionCheck.user);
      if (noticeBox) {
        showLoggedInNotice(noticeBox, sessionCheck.user);
      }
      showAuthMessage(
        messageBox,
        `Đăng nhập thành công (${getRoleLabel(sessionCheck.user.role)}). Đang chuyển về trang khóa học...`,
        "success"
      );

      window.setTimeout(() => {
        window.location.href = "../index.html";
      }, 600);
    } catch (error) {
      showAuthMessage(
        messageBox,
        "Không thể kết nối tới Backend. Vui lòng kiểm tra máy chủ và thử lại.",
        "error"
      );
      console.error("Lỗi khi gọi POST /api/auth/login:", error);
    } finally {
      setButtonLoading(submitBtn, false, "Đang đăng nhập...", "Đăng nhập");
    }
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initRegisterForm();
  initLoginForm();
});
