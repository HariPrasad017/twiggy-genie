from email.message import EmailMessage
import json
import logging
from pathlib import Path
import smtplib
from app.config import ROOT_DIR, get_settings

logger = logging.getLogger(__name__)

DEV_OUTBOX_DIR = ROOT_DIR / "backend" / ".dev_emails"


def send_password_reset_email(to_email: str, reset_link: str, expires_minutes: int) -> bool:
    """
    Send password reset email via configured SMTP server.
    In non-production environments without SMTP configured, writes the email payload
    to a gitignored local dev-only outbox file so developers can inspect reset links
    without exposing tokens in API responses or public logs.
    """
    settings = get_settings()
    subject = "Reset your Twiggy Genie password"
    text_body = (
        f"Hello,\n\n"
        f"We received a request to reset your Twiggy Genie password.\n"
        f"Open the link below within {expires_minutes} minutes to choose a new password:\n\n"
        f"{reset_link}\n\n"
        f"If you did not request this, you can safely ignore this email.\n"
    )
    html_body = (
        f"<p>Hello,</p>"
        f"<p>We received a request to reset your <strong>Twiggy Genie</strong> password.</p>"
        f"<p><a href=\"{reset_link}\">Reset your password</a> (expires in {expires_minutes} minutes).</p>"
        f"<p>If you did not request this, you can safely ignore this email.</p>"
    )

    if settings.SMTP_HOST and settings.SMTP_FROM_EMAIL:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = settings.SMTP_FROM_EMAIL
        msg["To"] = to_email
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")

        try:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                if settings.SMTP_USE_TLS:
                    server.starttls()
                if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                    server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                server.send_message(msg)
            return True
        except Exception as exc:
            logger.error("SMTP password reset delivery failed: %s", exc)
            return False

    if settings.ENV.lower() != "production":
        try:
            DEV_OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
            outbox_file = DEV_OUTBOX_DIR / "last_reset_email.json"
            outbox_file.write_text(
                json.dumps(
                    {
                        "to": to_email,
                        "subject": subject,
                        "reset_link": reset_link,
                        "expires_minutes": expires_minutes,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            logger.info("Password reset email captured in local dev outbox (SMTP not configured).")
            return True
        except Exception as exc:
            logger.warning("Could not write dev reset email outbox: %s", exc)
            return False

    logger.warning("SMTP is not configured in production; password reset email was not sent.")
    return False
