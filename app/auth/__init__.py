from app.auth.security import (
    hash_password,
    verify_password,
    generate_otp,
    hash_otp,
    verify_otp_hash,
    create_access_token,
    decode_access_token,
    set_auth_cookie,
    build_auth_response,
    issue_and_send_otp,
)
from app.auth.schemas import (
    UserSignUp,
    UserLogin,
    UserResponse,
    AuthResponse,
    OTPPendingResponse,
    VerifyOTPRequest,
    ResendOTPRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
)
from app.auth.deps import get_current_user, get_optional_user,resolve_ownership, require_admin
from app.auth.email_service import send_otp_email
from app.auth.router import router as auth_router

__all__ = [
    "auth_router",
    "hash_password",
    "verify_password",
    "generate_otp",
    "hash_otp",
    "verify_otp_hash",
    "create_access_token",
    "decode_access_token",
    "set_auth_cookie",
    "build_auth_response",
    "issue_and_send_otp",
    "send_otp_email",
    "UserSignUp",
    "UserLogin",
    "UserResponse",
    "AuthResponse",
    "OTPPendingResponse",
    "VerifyOTPRequest",
    "ResendOTPRequest",
    "get_current_user",
    "get_optional_user",
    "require_admin",
    "resolve_ownership",
    "ForgotPasswordRequest",
    "ResetPasswordRequest",
]