import html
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

    safe_name = html.escape(first_name.strip()) if first_name and first_name.strip() else ""
    greeting_html = f"Hi <strong>{safe_name}</strong>," if safe_name else "Hi there,"
    greeting_text = f"Hi {first_name.strip()}," if safe_name else "Hi there,"

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>RAGify Verification Code</title>
</head>
<body style="margin:0;padding:0;background-color:#f8fafc;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#1e293b;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#f8fafc;padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="max-width:480px;background-color:#ffffff;border:1px solid #e2e8f0;border-radius:14px;overflow:hidden;box-shadow:0 4px 12px rgba(15,23,42,0.05);">
          <!-- Top Accent Bar -->
          <tr>
            <td style="height:4px;background:linear-gradient(90deg,#0284c7,#2563eb);"></td>
          </tr>

          <!-- Brand Header -->
          <tr>
            <td style="padding:28px 32px 16px 32px;text-align:left;">
              <table role="presentation" cellspacing="0" cellpadding="0" border="0">
                <tr>
                  <td style="width:32px;height:32px;background-color:#0284c7;border-radius:8px;text-align:center;vertical-align:middle;color:#ffffff;font-size:16px;font-weight:bold;">
                    &#9889;
                  </td>
                  <td style="padding-left:10px;font-size:20px;font-weight:700;color:#0f172a;letter-spacing:-0.01em;">
                    RAG<span style="color:#0284c7;">ify</span>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Main Content -->
          <tr>
            <td style="padding:8px 32px 28px 32px;">
              <h1 style="margin:0 0 12px 0;font-size:20px;font-weight:700;color:#0f172a;">
                Verify your email address
              </h1>
              <p style="margin:0 0 14px 0;font-size:15px;line-height:1.6;color:#334155;">
                {greeting_html}
              </p>
              <p style="margin:0 0 22px 0;font-size:15px;line-height:1.6;color:#334155;">
                Use the verification code below to complete your RAGify sign-up:
              </p>

              <!-- OTP Code Box -->
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
                <tr>
                  <td align="center" style="background-color:#f0f9ff;border:1.5px solid #bae6fd;border-radius:10px;padding:18px 16px;">
                    <span style="font-family:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;font-size:32px;font-weight:700;letter-spacing:8px;color:#0369a1;display:inline-block;padding-left:8px;">
                      {otp_code}
                    </span>
                  </td>
                </tr>
              </table>

              <p style="margin:20px 0 0 0;font-size:13px;line-height:1.5;color:#64748b;">
                This code expires in <strong style="color:#334155;">10 minutes</strong>. For your security, never share this code with anyone.
              </p>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="background-color:#f8fafc;border-top:1px solid #e2e8f0;padding:16px 32px;">
              <p style="margin:0;font-size:12px;line-height:1.5;color:#94a3b8;">
                If you didn't request this verification code, you can safely ignore this email.
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    payload = {
        "sender": {"name": BREVO_SENDER_NAME, "email": BREVO_SENDER_EMAIL},
        "to": [{"email": to_email}],
        "subject": "RAGify verification code",
        "htmlContent": html_content,
        "textContent": (
            f"{greeting_text}\n\n"
            f"Your RAGify verification code is: {otp_code}\n\n"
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