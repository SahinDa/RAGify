import os
from datetime import datetime, timedelta, timezone
from typing import Optional
import bcrypt
import jwt
import hashlib
import hmac
import secrets
from fastapi import HTTPException, Response, status
from sqlalchemy.orm import Session
from app.db.models import User, EmailOTP
from app.auth.schemas import UserResponse, AuthResponse
from app.auth.email_service import send_otp_email, send_password_reset_otp_email

SECRET_KEY = os.getenv("JWT_SECRET_KEY", "your-fallback-secret-key-change-in-prod")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 60 * 24))  # 24 hours
COOKIE_MAX_AGE = 24 * 60 * 60
IS_PRODUCTION = os.getenv("ENVIRONMENT", "dev").lower() == "prod"
OTP_TTL_MINUTES = 10
RESEND_COOLDOWN_SECONDS = 45
MAX_OTP_ATTEMPTS = 5

def hash_password(password: str) -> str:
    """Hash raw password using bcrypt."""
    pwd_bytes = password.encode("utf-8")
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(pwd_bytes, salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify raw password against bcrypt hash."""
    pwd_bytes = plain_password.encode("utf-8")
    hash_bytes = hashed_password.encode("utf-8")
    return bcrypt.checkpw(pwd_bytes, hash_bytes)

def generate_otp() -> str:
    """Generate a cryptographically secure 6-digit numeric OTP."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp(email: str, otp: str, purpose: str = "signup") -> str:
    """Compute SHA-256 hex digest bound to the normalized email and OTP purpose."""
    normalized = f"{purpose}:{email.lower().strip()}:{otp.strip()}".encode("utf-8")
    return hashlib.sha256(normalized).hexdigest()


def verify_otp_hash(email: str, plain_otp: str, stored_hash: str, purpose: str = "signup") -> bool:
    """Constant-time verification of a 6-digit OTP against its stored SHA-256 hash."""
    expected_hash = hash_otp(email, plain_otp, purpose=purpose)
    return hmac.compare_digest(expected_hash, stored_hash)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create signed JWT token."""
    payload = data.copy()
    now = datetime.now(timezone.utc)
    
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    
    payload.update({"exp": expire, "iat": now})
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> Optional[dict]:
    """Decode and validate a JWT access token."""
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except (jwt.PyJWTError, Exception):
        return None

def set_auth_cookie(response: Response, token: str) -> None:
    """Helper to set consistent session cookies."""
    response.set_cookie(
        key="ragify_token",
        value=token,
        max_age=COOKIE_MAX_AGE,
        expires=COOKIE_MAX_AGE,
        httponly=False,
        samesite="lax",
        secure=IS_PRODUCTION,
        path="/",
    )
def build_auth_response(user: User, response: Response) -> AuthResponse:
    """Create JWT, attach session cookie, and build AuthResponse."""
    token = create_access_token(
        data={"sub": str(user.id), "role": int(user.role), "email": user.email}
    )
    set_auth_cookie(response, token)
    return AuthResponse(
        access_token=token,
        token_type="bearer",
        expires_in=COOKIE_MAX_AGE,
        user=UserResponse(
            id=str(user.id),
            email=user.email,
            first_name=user.first_name,
            last_name=user.last_name,
            role=int(user.role),
            created_at=user.created_at,
        ),
    )


def issue_and_send_otp(
    db: Session,
    email: str,
    first_name: str | None = None,
    enforce_cooldown: bool = True,
    purpose: str = "signup",
) -> None:
    """Enforce 45s cooldown, upsert single-active hashed OTP, and send via Brevo."""
    now = datetime.now(timezone.utc)
    otp_record = db.query(EmailOTP).filter(EmailOTP.email == email).first()

    if otp_record and enforce_cooldown:
        last_sent = otp_record.last_sent_at
        if last_sent.tzinfo is None:
            last_sent = last_sent.replace(tzinfo=timezone.utc)
        elapsed = (now - last_sent).total_seconds()
        if elapsed < RESEND_COOLDOWN_SECONDS:
            wait = int(RESEND_COOLDOWN_SECONDS - elapsed) + 1
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Please wait {wait} seconds before requesting a new OTP.",
            )

    otp = generate_otp()
    otp_hash = hash_otp(email, otp, purpose=purpose)
    expires_at = now + timedelta(minutes=OTP_TTL_MINUTES)

    if otp_record:
        otp_record.otp_hash = otp_hash
        otp_record.expires_at = expires_at
        otp_record.attempts = 0
        otp_record.last_sent_at = now
    else:
        db.add(
            EmailOTP(
                email=email,
                otp_hash=otp_hash,
                expires_at=expires_at,
                attempts=0,
                last_sent_at=now,
            )
        )

    db.commit()
    try:
        if purpose == "password_reset":
            send_password_reset_otp_email(email, otp, first_name=first_name)
        else:
            send_otp_email(email, otp, first_name=first_name)
    except Exception as exc:
        raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail=f"Failed to send verification email: {exc}",
        )
