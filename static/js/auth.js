let isLoginMode = true;
let currentUser = null;
let isDemoMode = true;

let pendingOtpEmail = "";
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
  const resendBtn = document.getElementById("resendOtpBtn");
  if (!resendBtn) return;

  if (otpCooldownSeconds > 0) {
    resendBtn.disabled = true;
    resendBtn.textContent = `Resend code in ${otpCooldownSeconds}s`;
  } else {
    resendBtn.disabled = false;
    resendBtn.textContent = "Resend code";
  }
}

function showOtpVerificationStep(email, cooldown = 45, infoMessage = "") {
  pendingOtpEmail = email;

  const modalTitle = document.getElementById("authModalTitle");
  const credForm = document.getElementById("authCredentialsForm");
  const otpForm = document.getElementById("otpVerificationForm");
  const toggleContainer = document.getElementById("authToggleContainer");
  const targetEmailEl = document.getElementById("otpTargetEmail");
  const otpInput = document.getElementById("authOtpInput");
  const errorEl = document.getElementById("authError");

  if (modalTitle) modalTitle.textContent = "Verify Your Email";
  if (credForm) credForm.style.display = "none";
  if (otpForm) otpForm.style.display = "flex";
  if (toggleContainer) toggleContainer.style.display = "none";
  if (targetEmailEl) targetEmailEl.textContent = email;
  if (errorEl) errorEl.textContent = infoMessage;

  if (otpInput) {
    otpInput.value = "";
    otpInput.focus();
  }

  startOtpCooldown(cooldown);
}

function backToAuthForm() {
  stopOtpTimer();
  pendingOtpEmail = "";

  const modalTitle = document.getElementById("authModalTitle");
  const credForm = document.getElementById("authCredentialsForm");
  const otpForm = document.getElementById("otpVerificationForm");
  const toggleContainer = document.getElementById("authToggleContainer");
  const errorEl = document.getElementById("authError");

  if (errorEl) errorEl.textContent = "";
  if (otpForm) otpForm.style.display = "none";
  if (credForm) credForm.style.display = "flex";
  if (toggleContainer) toggleContainer.style.display = "block";
  if (modalTitle)
    modalTitle.textContent = isLoginMode ? "Sign In" : "Create Account";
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
  const errorEl = document.getElementById("authError");

  if (errorEl) errorEl.textContent = "";

  if (isLoginMode) {
    if (modalTitle) modalTitle.textContent = "Sign In";
    if (submitBtn) submitBtn.textContent = "Sign In";
    if (toggleText) toggleText.textContent = "Don't have an account? Sign Up";
    if (nameFields) nameFields.style.display = "none";
    if (confirmPassField) confirmPassField.style.display = "none";
  } else {
    if (modalTitle) modalTitle.textContent = "Create Account";
    if (submitBtn) submitBtn.textContent = "Sign Up";
    if (toggleText) toggleText.textContent = "Already have an account? Sign In";
    if (nameFields) nameFields.style.display = "flex";
    if (confirmPassField) confirmPassField.style.display = "flex";
  }
}

function handleAuthKey(e) {
  if (e.key === "Enter") {
    e.preventDefault();
    submitAuth(e);
  }
}

async function submitAuth(e) {
  if (e && e.preventDefault) e.preventDefault();

  const emailEl = document.getElementById("authEmail");
  const passEl = document.getElementById("authPassword");
  const errorEl = document.getElementById("authError");
  const btn = document.getElementById("authSubmitBtn");

  const email = emailEl ? emailEl.value.trim() : "";
  const password = passEl ? passEl.value : "";

  if (errorEl) errorEl.textContent = "";

  if (!email || !password) {
    if (errorEl) errorEl.textContent = "Please fill in all required fields.";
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
      if (errorEl) errorEl.textContent = "Please enter your first name.";
      return;
    }

    if (password !== confirmPassword) {
      if (errorEl) errorEl.textContent = "Passwords do not match.";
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
    const data = await res.json();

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
    if (errorEl) errorEl.textContent = err.message;
  } finally {
    btn.disabled = false;
    btn.textContent = isLoginMode ? "Sign In" : "Sign Up";
  }
}

async function submitOtpVerification(e) {
  if (e && e.preventDefault) e.preventDefault();

  const otpInput = document.getElementById("authOtpInput");
  const errorEl = document.getElementById("authError");
  const verifyBtn = document.getElementById("otpVerifyBtn");

  const otp = otpInput ? otpInput.value.trim() : "";
  if (errorEl) errorEl.textContent = "";

  if (!/^\d{6}$/.test(otp)) {
    if (errorEl) errorEl.textContent = "Please enter a valid 6-digit code.";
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
    const data = await res.json();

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
    if (errorEl) errorEl.textContent = err.message;
  } finally {
    verifyBtn.disabled = false;
    verifyBtn.textContent = "Verify & Continue";
  }
}

async function handleResendOtp() {
  if (otpCooldownSeconds > 0 || !pendingOtpEmail) return;

  const resendBtn = document.getElementById("resendOtpBtn");
  const errorEl = document.getElementById("authError");
  const otpInput = document.getElementById("authOtpInput");

  if (errorEl) errorEl.textContent = "";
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
    const data = await res.json();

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
    if (errorEl) errorEl.textContent = err.message;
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

    const data = await res.json();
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
