import html
import os
from pathlib import Path
from string import Template
import httpx
from dotenv import load_dotenv

load_dotenv(override=True)

BREVO_API_KEY = (os.getenv("BREVO_API_KEY") or "").strip()
BREVO_SENDER_EMAIL = (os.getenv("BREVO_SENDER_EMAIL") or "").strip()
BREVO_SENDER_NAME = (os.getenv("BREVO_SENDER_NAME") or "RAGify").strip()
BREVO_SEND_URL = "https://api.brevo.com/v3/smtp/email"

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
OTP_CARD_TEMPLATE = Template((TEMPLATE_DIR / "otp_card.html").read_text(encoding="utf-8"))


def _send_brevo_otp_email(
    to_email: str,
    otp_code: str,
    subject: str,
    heading: str,
    intro_text: str,
    first_name: str | None = None,
) -> None:
    """Render otp_card.html and send via Brevo v3 Transactional API."""
    if not BREVO_API_KEY or not BREVO_SENDER_EMAIL:
        print(f"[DEV OTP | {subject}] {to_email} -> {otp_code}")
        return

    clean_name = first_name.strip() if first_name and first_name.strip() else ""
    greeting_html = f"Hi <strong>{html.escape(clean_name)}</strong>," if clean_name else "Hi there,"
    greeting_text = f"Hi {clean_name}," if clean_name else "Hi there,"

    html_content = OTP_CARD_TEMPLATE.safe_substitute(
        subject=html.escape(subject),
        heading=html.escape(heading),
        greeting_html=greeting_html,
        intro_text=html.escape(intro_text),
        otp_code=html.escape(otp_code),
    )

    payload = {
        "sender": {"name": BREVO_SENDER_NAME, "email": BREVO_SENDER_EMAIL},
        "to": [{"email": to_email}],
        "subject": subject,
        "htmlContent": html_content,
        "textContent": (
            f"{greeting_text}\n\n"
            f"{intro_text}\n\n"
            f"Code: {otp_code}\n\n"
            f"This code expires in 10 minutes. If you didn't request this, you can safely ignore this email."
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


def send_otp_email(to_email: str, otp_code: str, first_name: str | None = None) -> None:
    """Send a 6-digit signup verification OTP."""
    _send_brevo_otp_email(
        to_email=to_email,
        otp_code=otp_code,
        subject="RAGify verification code",
        heading="Verify your email address",
        intro_text="Use the verification code below to complete your RAGify sign-up:",
        first_name=first_name,
    )


def send_password_reset_otp_email(to_email: str, otp_code: str, first_name: str | None = None) -> None:
    """Send a 6-digit password reset OTP."""
    _send_brevo_otp_email(
        to_email=to_email,
        otp_code=otp_code,
        subject="RAGify password reset code",
        heading="Reset your password",
        intro_text="Use the verification code below to reset your RAGify password:",
        first_name=first_name,
    )