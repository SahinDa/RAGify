let isLoginMode = true;
let currentUser = null;
let isDemoMode = true;

let pendingOtpEmail = "";
let pendingResetEmail = "";
let otpCooldownSeconds = 0;
let otpTimerInterval = null;

function getAuthHeaders() {
  const token = localStorage.getItem("ragify_token");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

function extractApiError(data, fallback = "Authentication failed.") {
  if (!data) return fallback;
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail) && data.detail.length > 0) {
    return data.detail[0].msg || JSON.stringify(data.detail[0]);
  }
  return fallback;
}

function setAuthMessage(message = "", isSuccess = false) {
  const errorEl = document.getElementById("authError");
  if (!errorEl) return;
  errorEl.textContent = message;
  errorEl.classList.toggle("success", isSuccess);
}

function stopOtpTimer() {
  if (otpTimerInterval) {
    clearInterval(otpTimerInterval);
    otpTimerInterval = null;
  }
}

function startOtpCooldown(seconds = 45) {
  stopOtpTimer();
  otpCooldownSeconds = seconds;
  updateResendButtonUI();

  otpTimerInterval = setInterval(() => {
    otpCooldownSeconds -= 1;
    if (otpCooldownSeconds <= 0) {
      otpCooldownSeconds = 0;
      stopOtpTimer();
    }
    updateResendButtonUI();
  }, 1000);
}

function updateResendButtonUI() {
  const buttons = [
    document.getElementById("resendOtpBtn"),
    document.getElementById("resendResetOtpBtn"),
  ];

  buttons.forEach((btn) => {
    if (!btn) return;
    if (otpCooldownSeconds > 0) {
      btn.disabled = true;
      btn.textContent = `Resend code in ${otpCooldownSeconds}s`;
    } else {
      btn.disabled = false;
      btn.textContent = "Resend code";
    }
  });
}

function hideAllAuthForms() {
  [
    "authCredentialsForm",
    "otpVerificationForm",
    "forgotPasswordForm",
    "resetPasswordForm",
  ].forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.style.display = "none";
  });
}

function showOtpVerificationStep(email, cooldown = 45, infoMessage = "") {
  pendingOtpEmail = email;
  hideAllAuthForms();

  const modalTitle = document.getElementById("authModalTitle");
  const otpForm = document.getElementById("otpVerificationForm");
  const toggleContainer = document.getElementById("authToggleContainer");
  const targetEmailEl = document.getElementById("otpTargetEmail");
  const otpInput = document.getElementById("authOtpInput");

  if (modalTitle) modalTitle.textContent = "Verify Your Email";
  if (otpForm) otpForm.style.display = "flex";
  if (toggleContainer) toggleContainer.style.display = "none";
  if (targetEmailEl) targetEmailEl.textContent = email;
  setAuthMessage(infoMessage, false);

  if (otpInput) {
    otpInput.value = "";
    otpInput.focus();
  }

  startOtpCooldown(cooldown);
}

function showForgotPasswordRequestStep() {
  stopOtpTimer();
  hideAllAuthForms();

  const modalTitle = document.getElementById("authModalTitle");
  const forgotForm = document.getElementById("forgotPasswordForm");
  const toggleContainer = document.getElementById("authToggleContainer");
  const emailInput = document.getElementById("authEmail");
  const forgotEmailInput = document.getElementById("forgotEmailInput");

  if (modalTitle) modalTitle.textContent = "Reset Password";
  if (forgotForm) forgotForm.style.display = "flex";
  if (toggleContainer) toggleContainer.style.display = "none";
  setAuthMessage("");

  if (forgotEmailInput) {
    if (emailInput && emailInput.value.trim()) {
      forgotEmailInput.value = emailInput.value.trim();
    }
    forgotEmailInput.focus();
  }
}

function showResetPasswordStep(email, cooldown = 45, infoMessage = "") {
  pendingResetEmail = email;
  hideAllAuthForms();

  const modalTitle = document.getElementById("authModalTitle");
  const resetForm = document.getElementById("resetPasswordForm");
  const toggleContainer = document.getElementById("authToggleContainer");
  const targetEmailEl = document.getElementById("resetTargetEmail");
  const otpInput = document.getElementById("resetOtpInput");
  const newPassInput = document.getElementById("resetNewPassword");
  const confirmPassInput = document.getElementById("resetConfirmPassword");

  if (modalTitle) modalTitle.textContent = "Set New Password";
  if (resetForm) resetForm.style.display = "flex";
  if (toggleContainer) toggleContainer.style.display = "none";
  if (targetEmailEl) targetEmailEl.textContent = email;
  setAuthMessage(infoMessage, Boolean(infoMessage));

  if (newPassInput) newPassInput.value = "";
  if (confirmPassInput) confirmPassInput.value = "";
  if (otpInput) {
    otpInput.value = "";
    otpInput.focus();
  }

  startOtpCooldown(cooldown);
}

function backToAuthForm(
  infoMessage = "",
  isSuccess = false,
  prefillEmail = "",
) {
  stopOtpTimer();
  pendingOtpEmail = "";
  pendingResetEmail = "";
  hideAllAuthForms();

  const modalTitle = document.getElementById("authModalTitle");
  const credForm = document.getElementById("authCredentialsForm");
  const toggleContainer = document.getElementById("authToggleContainer");
  const forgotRow = document.getElementById("forgotPasswordRow");
  const emailInput = document.getElementById("authEmail");

  setAuthMessage(infoMessage, isSuccess);
  if (credForm) credForm.style.display = "flex";
  if (toggleContainer) toggleContainer.style.display = "block";
  if (forgotRow) forgotRow.style.display = isLoginMode ? "flex" : "none";
  if (modalTitle) {
    modalTitle.textContent = isLoginMode ? "Sign In" : "Create Account";
  }
  if (prefillEmail && emailInput) {
    emailInput.value = prefillEmail;
  }
}

function openAuthModal() {
  backToAuthForm();

  const modal = document.getElementById("authModal");
  if (modal) modal.classList.add("active");

  const emailInput = document.getElementById("authEmail");
  if (emailInput) emailInput.focus();
}

function closeAuthModal() {
  stopOtpTimer();
  const modal = document.getElementById("authModal");
  if (modal) modal.classList.remove("active");
}

function handleOverlayClick(e) {
  if (e && e.target && e.target.id === "authModal") {
    closeAuthModal();
  }
}

function toggleProfileDropdown(e) {
  if (e) e.stopPropagation();
  const dropdown = document.getElementById("profileDropdown");
  if (dropdown) dropdown.classList.toggle("open");
}

window.addEventListener("click", () => {
  const dropdown = document.getElementById("profileDropdown");
  if (dropdown) dropdown.classList.remove("open");
});

function toggleAuthMode() {
  isLoginMode = !isLoginMode;

  const modalTitle = document.getElementById("authModalTitle");
  const submitBtn = document.getElementById("authSubmitBtn");
  const toggleText = document.getElementById("authToggleText");
  const nameFields = document.getElementById("signupNameFields");
  const confirmPassField = document.getElementById("confirmPasswordField");
  const forgotRow = document.getElementById("forgotPasswordRow");

  setAuthMessage("");

  if (isLoginMode) {
    if (modalTitle) modalTitle.textContent = "Sign In";
    if (submitBtn) submitBtn.textContent = "Sign In";
    if (toggleText) toggleText.textContent = "Don't have an account? Sign Up";
    if (nameFields) nameFields.style.display = "none";
    if (confirmPassField) confirmPassField.style.display = "none";
    if (forgotRow) forgotRow.style.display = "flex";
  } else {
    if (modalTitle) modalTitle.textContent = "Create Account";
    if (submitBtn) submitBtn.textContent = "Sign Up";
    if (toggleText) toggleText.textContent = "Already have an account? Sign In";
    if (nameFields) nameFields.style.display = "flex";
    if (confirmPassField) confirmPassField.style.display = "flex";
    if (forgotRow) forgotRow.style.display = "none";
  }
}

function handleAuthKey(e) {
  if (e.key === "Enter") {
    e.preventDefault();
    submitAuth(e);
  }
}

async function parseJsonSafe(res) {
  const text = await res.text();
  try {
    return text ? JSON.parse(text) : {};
  } catch {
    return { detail: text || `Server error (${res.status})` };
  }
}

async function submitAuth(e) {
  if (e && e.preventDefault) e.preventDefault();

  const emailEl = document.getElementById("authEmail");
  const passEl = document.getElementById("authPassword");
  const btn = document.getElementById("authSubmitBtn");

  const email = emailEl ? emailEl.value.trim() : "";
  const password = passEl ? passEl.value : "";

  setAuthMessage("");

  if (!email || !password) {
    setAuthMessage("Please fill in all required fields.");
    return;
  }

  let payload = { email, password };

  if (!isLoginMode) {
    const firstNameEl = document.getElementById("authFirstName");
    const lastNameEl = document.getElementById("authLastName");
    const confirmPassEl = document.getElementById("authConfirmPassword");

    const firstName = firstNameEl ? firstNameEl.value.trim() : "";
    const lastName = lastNameEl ? lastNameEl.value.trim() : "";
    const confirmPassword = confirmPassEl ? confirmPassEl.value : "";

    if (!firstName) {
      setAuthMessage("Please enter your first name.");
      return;
    }

    if (password !== confirmPassword) {
      setAuthMessage("Passwords do not match.");
      return;
    }

    payload.first_name = firstName;
    if (lastName) payload.last_name = lastName;
  }

  btn.disabled = true;
  btn.textContent = "Processing...";

  const endpoint = isLoginMode ? "/auth/login" : "/auth/signup";

  try {
    const res = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify(payload),
    });
    const data = await parseJsonSafe(res);

    // Unverified user tried to sign in -> backend triggered OTP and returned 403
    if (res.status === 403 && isLoginMode) {
      showOtpVerificationStep(email.toLowerCase(), 45, extractApiError(data));
      return;
    }

    if (!res.ok) {
      throw new Error(extractApiError(data));
    }

    // Signup step 1 succeeded -> transition to 6-digit OTP entry
    if (!isLoginMode && data.status === "otp_sent") {
      showOtpVerificationStep(
        data.email || email.toLowerCase(),
        data.cooldown_seconds || 45,
      );
      return;
    }

    // Login succeeded -> establish session
    if (data.access_token) {
      localStorage.setItem("ragify_token", data.access_token);
    }

    setLoggedInState(data.user);
    closeAuthModal();

    if (passEl) passEl.value = "";
    const confirmPassEl = document.getElementById("authConfirmPassword");
    if (confirmPassEl) confirmPassEl.value = "";
  } catch (err) {
    setAuthMessage(err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = isLoginMode ? "Sign In" : "Sign Up";
  }
}

async function submitOtpVerification(e) {
  if (e && e.preventDefault) e.preventDefault();

  const otpInput = document.getElementById("authOtpInput");
  const verifyBtn = document.getElementById("otpVerifyBtn");

  const otp = otpInput ? otpInput.value.trim() : "";
  setAuthMessage("");

  if (!/^\d{6}$/.test(otp)) {
    setAuthMessage("Please enter a valid 6-digit code.");
    return;
  }

  verifyBtn.disabled = true;
  verifyBtn.textContent = "Verifying...";

  try {
    const res = await fetch("/auth/verify-otp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ email: pendingOtpEmail, otp }),
    });
   const data = await parseJsonSafe(res); 

    if (!res.ok) {
      // Enforce 45s resend lock on wrong/expired OTP attempt
      if (otpCooldownSeconds === 0) {
        startOtpCooldown(45);
      }
      if (otpInput) {
        otpInput.value = "";
        otpInput.focus();
      }
      throw new Error(extractApiError(data, "Invalid verification code."));
    }

    if (data.access_token) {
      localStorage.setItem("ragify_token", data.access_token);
    }

    stopOtpTimer();
    setLoggedInState(data.user);
    closeAuthModal();

    const passEl = document.getElementById("authPassword");
    const confirmPassEl = document.getElementById("authConfirmPassword");
    if (passEl) passEl.value = "";
    if (confirmPassEl) confirmPassEl.value = "";
  } catch (err) {
    setAuthMessage(err.message);
  } finally {
    verifyBtn.disabled = false;
    verifyBtn.textContent = "Verify & Continue";
  }
}

async function handleResendOtp() {
  if (otpCooldownSeconds > 0 || !pendingOtpEmail) return;

  const resendBtn = document.getElementById("resendOtpBtn");
  const otpInput = document.getElementById("authOtpInput");

  setAuthMessage("");
  if (resendBtn) {
    resendBtn.disabled = true;
    resendBtn.textContent = "Sending...";
  }

  try {
    const res = await fetch("/auth/resend-otp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ email: pendingOtpEmail }),
    });
    const data = await parseJsonSafe(res);

    if (!res.ok) {
      throw new Error(
        extractApiError(data, "Could not resend verification code."),
      );
    }

    if (otpInput) {
      otpInput.value = "";
      otpInput.focus();
    }
    startOtpCooldown(data.cooldown_seconds || 45);
  } catch (err) {
    setAuthMessage(err.message);
    updateResendButtonUI();
  }
}

async function submitForgotPassword(e) {
  if (e && e.preventDefault) e.preventDefault();

  const emailEl = document.getElementById("forgotEmailInput");
  const btn = document.getElementById("forgotSubmitBtn");
  const email = emailEl ? emailEl.value.trim().toLowerCase() : "";

  setAuthMessage("");
  if (!email) {
    setAuthMessage("Please enter your email address.");
    return;
  }

  btn.disabled = true;
  btn.textContent = "Sending...";

  try {
    const res = await fetch("/auth/forgot-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ email }),
    });
    const data = await parseJsonSafe(res);

    if (!res.ok) {
      throw new Error(extractApiError(data, "Could not send reset code."));
    }

    showResetPasswordStep(
      data.email || email,
      data.cooldown_seconds || 45,
      data.message ||
        "If an account exists for this email, a reset code has been sent.",
    );
  } catch (err) {
    setAuthMessage(err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "Send Reset Code";
  }
}

async function submitResetPassword(e) {
  if (e && e.preventDefault) e.preventDefault();

  const otpInput = document.getElementById("resetOtpInput");
  const newPassInput = document.getElementById("resetNewPassword");
  const confirmPassInput = document.getElementById("resetConfirmPassword");
  const btn = document.getElementById("resetSubmitBtn");

  const otp = otpInput ? otpInput.value.trim() : "";
  const newPassword = newPassInput ? newPassInput.value : "";
  const confirmPassword = confirmPassInput ? confirmPassInput.value : "";

  setAuthMessage("");

  if (!/^\d{6}$/.test(otp)) {
    setAuthMessage("Please enter a valid 6-digit reset code.");
    return;
  }

  if (newPassword.length < 6) {
    setAuthMessage("Password must be at least 6 characters.");
    return;
  }

  if (newPassword !== confirmPassword) {
    setAuthMessage("Passwords do not match.");
    return;
  }

  btn.disabled = true;
  btn.textContent = "Updating...";

  try {
    const res = await fetch("/auth/reset-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({
        email: pendingResetEmail,
        otp,
        new_password: newPassword,
      }),
    });
    const data = await parseJsonSafe(res);

    if (!res.ok) {
      if (otpCooldownSeconds === 0) {
        startOtpCooldown(45);
      }
      if (otpInput) {
        otpInput.value = "";
        otpInput.focus();
      }
      throw new Error(extractApiError(data, "Invalid reset code."));
    }

    const emailToPrefill = pendingResetEmail;
    isLoginMode = true;
    const passEl = document.getElementById("authPassword");
    if (passEl) passEl.value = "";

    backToAuthForm(
      data.message ||
        "Password updated. Please sign in with your new password.",
      true,
      emailToPrefill,
    );

    if (passEl) passEl.focus();
  } catch (err) {
    setAuthMessage(err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "Reset Password";
  }
}

async function handleResendResetOtp() {
  if (otpCooldownSeconds > 0 || !pendingResetEmail) return;

  const resendBtn = document.getElementById("resendResetOtpBtn");
  const otpInput = document.getElementById("resetOtpInput");

  setAuthMessage("");
  if (resendBtn) {
    resendBtn.disabled = true;
    resendBtn.textContent = "Sending...";
  }

  try {
    const res = await fetch("/auth/forgot-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ email: pendingResetEmail }),
    });
    const data = await parseJsonSafe(res);

    if (!res.ok) {
      throw new Error(extractApiError(data, "Could not resend reset code."));
    }

    if (otpInput) {
      otpInput.value = "";
      otpInput.focus();
    }
    startOtpCooldown(data.cooldown_seconds || 45);
    setAuthMessage(
      "A new reset code has been sent if the account exists.",
      true,
    );
  } catch (err) {
    setAuthMessage(err.message);
    updateResendButtonUI();
  }
}

async function handleLogout(e) {
  if (e && e.stopPropagation) e.stopPropagation();

  try {
    await fetch("/auth/logout", {
      method: "POST",
      headers: getAuthHeaders(),
      credentials: "include",
    });
  } catch (err) {
    console.warn("Backend logout request failed:", err);
  }

  localStorage.removeItem("ragify_token");
  setDemoModeState();

  if (typeof resetConversation === "function") {
    resetConversation();
  }
}

async function checkSession() {
  try {
    const res = await fetch("/auth/me", {
      headers: getAuthHeaders(),
      credentials: "include",
    });

    if (!res.ok) {
      setDemoModeState();
      return;
    }

    const data = await parseJsonSafe(res);
    if (data && data.authenticated && data.user) {
      setLoggedInState(data.user);
    } else {
      setDemoModeState();
    }
  } catch (err) {
    console.error("Session check fallback to demo:", err);
    setDemoModeState();
  }
}

function setLoggedInState(user) {
  if (!user) return;
  currentUser = user;
  isDemoMode = false;

  const authBtn = document.getElementById("authBtn");
  const demoBadge = document.getElementById("demoBadge");
  const profileContainer = document.getElementById("profileContainer");

  if (demoBadge) demoBadge.style.display = "none";
  if (authBtn) authBtn.style.display = "none";
  if (profileContainer) profileContainer.style.display = "inline-flex";

  let displayName = user.first_name
    ? user.last_name
      ? `${user.first_name} ${user.last_name}`
      : user.first_name
    : user.email
      ? user.email.split("@")[0]
      : "User";

  const initial = (user.first_name || displayName || "U")
    .trim()
    .charAt(0)
    .toUpperCase();
  const roleName = user.role === 2 || user.role === "admin" ? "ADMIN" : "USER";

  const userAvatar = document.getElementById("userAvatar");
  const headerUserName = document.getElementById("headerUserName");
  const dropdownEmail = document.getElementById("dropdownEmail");
  const dropdownRoleBadge = document.getElementById("dropdownRoleBadge");

  if (userAvatar) userAvatar.textContent = initial;
  if (headerUserName) headerUserName.textContent = displayName;
  if (dropdownEmail) dropdownEmail.textContent = user.email || "";
  if (dropdownRoleBadge) {
    dropdownRoleBadge.textContent = roleName;
    dropdownRoleBadge.style.display = "inline-block";
  }
}

function setDemoModeState() {
  currentUser = null;
  isDemoMode = true;

  const authBtn = document.getElementById("authBtn");
  const demoBadge = document.getElementById("demoBadge");
  const profileContainer = document.getElementById("profileContainer");

  if (demoBadge) demoBadge.style.display = "inline-flex";
  if (authBtn) authBtn.style.display = "inline-flex";
  if (profileContainer) profileContainer.style.display = "none";

  const dropdown = document.getElementById("profileDropdown");
  if (dropdown) dropdown.classList.remove("open");
}

document.addEventListener("DOMContentLoaded", () => {
  checkSession();
});
