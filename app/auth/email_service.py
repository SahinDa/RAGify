import os
import httpx
from dotenv import load_dotenv

load_dotenv(override=True)

BREVO_API_KEY = (os.getenv("BREVO_API_KEY") or "").strip()
BREVO_SENDER_EMAIL = (os.getenv("BREVO_SENDER_EMAIL") or "").strip()
BREVO_SENDER_NAME = (os.getenv("BREVO_SENDER_NAME") or "RAGify").strip()
BREVO_SEND_URL = "https://api.brevo.com/v3/smtp/email"


def send_otp_email(to_email: str, otp_code: str, first_name: str | None = None) -> None:
    """Send a 6-digit signup verification OTP via Brevo v3 Transactional API."""
    if not BREVO_API_KEY or not BREVO_SENDER_EMAIL:
        print(f"[DEV OTP] {to_email} -> {otp_code}")
        return

    greeting = f"Hi {first_name}," if first_name else "Hi,"
    payload = {
        "sender": {"name": BREVO_SENDER_NAME, "email": BREVO_SENDER_EMAIL},
        "to": [{"email": to_email}],
        "subject": f"{otp_code} is your RAGify verification code",
        "htmlContent": (
            f"<div style='font-family:sans-serif;max-width:480px;margin:auto;padding:24px;'>"
            f"<p>{greeting}</p>"
            f"<p>Your RAGify verification code is:</p>"
            f"<p style='font-size:28px;font-weight:bold;letter-spacing:4px;'>{otp_code}</p>"
            f"<p>This code expires in 10 minutes. If you didn't request this, you can ignore this email.</p>"
            f"</div>"
        ),
        "textContent": (
            f"{greeting}\n\n"
            f"Your RAGify verification code is: {otp_code}\n\n"
            f"This code expires in 10 minutes."
        ),
    }

    with httpx.Client(timeout=10.0) as client:
        response = client.post(
            BREVO_SEND_URL,
            headers={
                "api-key": BREVO_API_KEY,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json=payload,
        )
        response.raise_for_status()