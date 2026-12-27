import os
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session
from datetime import datetime, timezone 

from app.db.database import get_db
from app.db.models import User, UserRole, EmailOTP
from app.auth.schemas import (
    ForgotPasswordRequest,
    ResetPasswordRequest,
    UserSignUp,
    UserLogin,
    UserResponse,
    AuthResponse,
    OTPPendingResponse,
    VerifyOTPRequest,
    ResendOTPRequest,
)
from app.auth.security import (
    RESEND_COOLDOWN_SECONDS,
    MAX_OTP_ATTEMPTS,
    hash_password,
    verify_password,
    verify_otp_hash,
    build_auth_response,
    issue_and_send_otp,
)
from app.auth.deps import get_current_user, get_current_user_or_guest, DemoUser

router = APIRouter(prefix="/auth", tags=["Authentication"])



@router.post("/signup", response_model=OTPPendingResponse, status_code=status.HTTP_200_OK)
def signup(data: UserSignUp, response: Response, db: Session = Depends(get_db)):
    """Register a new user account."""
    normalized_email = data.email.lower().strip()
    first_name = data.first_name.strip()
    if not first_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="First name cannot be empty.",
        )

    last_name = data.last_name.strip() if data.last_name and data.last_name.strip() else None
    existing_user = db.query(User).filter(User.email == normalized_email).first()
    if existing_user:
        if existing_user.is_verified:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Account already exists. Please log in.",
            )
        existing_user.first_name = first_name
        existing_user.last_name = last_name
        existing_user.hashed_password = hash_password(data.password)
        db.commit()    
    else:
        new_user = User(
            email=normalized_email,
            hashed_password=hash_password(data.password),
            first_name=first_name,
            last_name=last_name,
            role=UserRole.USER,
            is_verified=False,
        )
        db.add(new_user)
        db.commit()
    issue_and_send_otp(db, normalized_email, first_name=first_name, enforce_cooldown=True)
    
    return OTPPendingResponse(
        status="otp_sent",
        message="Verification code sent to your email.",
        email=normalized_email,
        cooldown_seconds=RESEND_COOLDOWN_SECONDS,
    )    
    
@router.post("/verify-otp", response_model=AuthResponse)
def verify_otp(payload: VerifyOTPRequest, response: Response, db: Session = Depends(get_db)):
    """Verify 6-digit email OTP, activate account, and issue JWT session."""
    normalized_email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == normalized_email).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")

    if user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email is already verified. Please log in.",
        )

    otp_record = db.query(EmailOTP).filter(EmailOTP.email == normalized_email).first()
    if not otp_record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active OTP found. Please request a new code.",
        )

    if otp_record.attempts >= MAX_OTP_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed attempts. Please request a new OTP.",
        )

    now = datetime.now(timezone.utc)
    expires_at = otp_record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if now > expires_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP has expired. Please request a new code.",
        )

    if not verify_otp_hash(normalized_email, payload.otp, otp_record.otp_hash):
        otp_record.attempts += 1
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid OTP code.",
        )

    user.is_verified = True
    db.delete(otp_record)
    db.commit()
    db.refresh(user)

    return build_auth_response(user, response)


@router.post("/resend-otp", response_model=OTPPendingResponse)
def resend_otp(payload: ResendOTPRequest, db: Session = Depends(get_db)):
    """Generate and send a fresh OTP after the 45-second cooldown."""
    normalized_email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == normalized_email).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")

    if user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account is already verified. Please log in.",
        )

    issue_and_send_otp(db, normalized_email, first_name=user.first_name, enforce_cooldown=True)

    return OTPPendingResponse(
        status="otp_sent",
        message="A new verification code has been sent.",
        email=normalized_email,
        cooldown_seconds=RESEND_COOLDOWN_SECONDS,
    )    

@router.post("/forgot-password", response_model=OTPPendingResponse)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """Send a password reset OTP if a verified account exists for the email."""
    normalized_email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == normalized_email).first()

    if user and user.is_verified:
        issue_and_send_otp(
            db,
            normalized_email,
            first_name=user.first_name,
            enforce_cooldown=True,
            purpose="password_reset",
        )

    return OTPPendingResponse(
        status="otp_sent",
        message="If an account exists for this email, a reset code has been sent.",
        email=normalized_email,
        cooldown_seconds=RESEND_COOLDOWN_SECONDS,
    )


@router.post("/reset-password", status_code=status.HTTP_200_OK)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    """Verify password reset OTP and update the user's password."""
    normalized_email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == normalized_email).first()
    if not user or not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset request.",
        )

    otp_record = db.query(EmailOTP).filter(EmailOTP.email == normalized_email).first()
    if not otp_record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active reset code found. Please request a new code.",
        )

    if otp_record.attempts >= MAX_OTP_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed attempts. Please request a new code.",
        )

    now = datetime.now(timezone.utc)
    expires_at = otp_record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if now > expires_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset code has expired. Please request a new code.",
        )

    if not verify_otp_hash(
        normalized_email, payload.otp, otp_record.otp_hash, purpose="password_reset"
    ):
        otp_record.attempts += 1
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid reset code.",
        )

    user.hashed_password = hash_password(payload.new_password)
    db.delete(otp_record)
    db.commit()

    return {"status": "success", "message": "Password updated. Please sign in with your new password."}

@router.post("/login", response_model=AuthResponse)
def login(credentials: UserLogin, response: Response, db: Session = Depends(get_db)):
    """Authenticate credentials and issue a signed JWT access token."""
    normalized_email = credentials.email.lower().strip()
    user = db.query(User).filter(User.email == normalized_email).first()
    if not user or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_verified:
        try:
            issue_and_send_otp(db, normalized_email, first_name=user.first_name, enforce_cooldown=True)
        except HTTPException:
            pass
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email not verified. Please verify the OTP sent to your email.",
        )

    return build_auth_response(user, response)


@router.post("/logout", status_code=status.HTTP_200_OK)
def logout(response: Response, current_user: User = Depends(get_current_user)):
    """Terminate the current user session."""
    response.delete_cookie(key="ragify_token", path="/")
    return {"message": "Successfully logged out", "status": "success"}


@router.get("/me")
def get_me(user=Depends(get_current_user_or_guest)):
    """Retrieve details for active user session; returns DemoUser directly for guests."""
    if isinstance(user, DemoUser) or getattr(user, "is_public", False):
        return {
            "authenticated": False,
            "is_public": True,
            "user": user,
        }

    return {
        "authenticated": True,
        "is_public": False,
        "user": UserResponse.model_validate(user),
    }