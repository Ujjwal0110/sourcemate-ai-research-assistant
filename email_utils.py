import html
import os
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from dotenv import load_dotenv


class EmailConfigurationError(Exception):
    """Raised when required SMTP email settings are missing from environment variables."""


class EmailDeliveryError(Exception):
    """Raised when sending an email through the configured SMTP server fails."""


@dataclass(frozen=True)
class EmailSettings:
    """SMTP configuration loaded from environment variables."""

    host: str
    port: int
    username: str
    password: str
    from_email: str
    use_tls: bool
    use_ssl: bool


def load_email_settings() -> EmailSettings:
    """Read SMTP email settings from environment variables / .env."""
    load_dotenv(override=True)
    host = os.getenv("SMTP_HOST", "").strip()
    if not host:
        raise EmailConfigurationError(
            "Email delivery is not configured. Set SMTP_HOST in .env."
        )

    raw_port = os.getenv("SMTP_PORT", "587").strip()
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise EmailConfigurationError("SMTP_PORT must be a valid integer.") from exc

    username = os.getenv("SMTP_USER", "").strip()
    password = os.getenv("SMTP_PASSWORD", "")
    from_email = (os.getenv("SMTP_FROM_EMAIL", "").strip() or username).strip()
    if not from_email:
        raise EmailConfigurationError(
            "Set SMTP_FROM_EMAIL or SMTP_USER in .env to send emails."
        )

    use_tls = os.getenv("SMTP_USE_TLS", "true").strip().lower() not in {
        "0",
        "false",
        "no",
        "off",
    }
    raw_ssl = os.getenv("SMTP_USE_SSL", "").strip().lower()
    use_ssl = raw_ssl in {"1", "true", "yes", "on"} or (not raw_ssl and port == 465)

    return EmailSettings(
        host=host,
        port=port,
        username=username,
        password=password,
        from_email=from_email,
        use_tls=use_tls,
        use_ssl=use_ssl,
    )


def _send_action_email(
    to_email: str,
    subject: str,
    plain_body: str,
    html_intro: str,
    button_label: str,
    action_url: str,
    html_footer: str,
    recipient_name: str,
    settings: EmailSettings | None = None,
) -> None:
    """Build and send an HTML + plain-text action email via the configured SMTP server."""
    cfg = settings or load_email_settings()

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"SourceMate <{cfg.from_email}>"
    msg["To"] = to_email
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(
        domain=cfg.from_email.split("@")[-1] if "@" in cfg.from_email else None
    )

    display_name = recipient_name.strip() or "there"
    msg.set_content(plain_body)

    safe_name = html.escape(display_name)
    safe_url = html.escape(action_url, quote=True)
    msg.add_alternative(
        f"""<!DOCTYPE html>
<html>
  <body style="font-family: Arial, sans-serif; line-height: 1.5; color: #0f172a;">
    <p>Hi {safe_name},</p>
    <p>{html.escape(html_intro)}</p>
    <p style="margin: 20px 0;">
      <a href="{safe_url}" style="background:#4f46e5;color:#ffffff;padding:10px 18px;border-radius:8px;text-decoration:none;font-weight:bold;">{html.escape(button_label)}</a>
    </p>
    <p style="font-size:13px;color:#475569;">If the button does not work, copy and paste this link into your browser:<br />{safe_url}</p>
    <p style="font-size:13px;color:#64748b;">{html.escape(html_footer)}</p>
  </body>
</html>""",
        subtype="html",
    )

    try:
        if cfg.use_ssl:
            with smtplib.SMTP_SSL(cfg.host, cfg.port, timeout=15) as server:
                if cfg.username and cfg.password:
                    server.login(cfg.username, cfg.password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(cfg.host, cfg.port, timeout=15) as server:
                if cfg.use_tls:
                    server.starttls()
                if cfg.username and cfg.password:
                    server.login(cfg.username, cfg.password)
                server.send_message(msg)
    except Exception as exc:
        raise EmailDeliveryError("Unable to send email.") from exc


def send_password_reset_email(
    to_email: str,
    recipient_name: str,
    reset_url: str,
    ttl_minutes: int,
    settings: EmailSettings | None = None,
) -> None:
    """Send a time-limited, single-use password reset link via SMTP."""
    display_name = recipient_name.strip() or "there"
    plain_body = (
        f"Hi {display_name},\n\n"
        "We received a request to reset your SourceMate password.\n"
        f"Use the single-use link below within {ttl_minutes} minutes to choose a new password:\n\n"
        f"{reset_url}\n\n"
        "If you did not request a password reset, you can safely ignore this email. "
        "Your password will remain unchanged.\n"
    )
    _send_action_email(
        to_email=to_email,
        subject="Reset your SourceMate password",
        plain_body=plain_body,
        html_intro=(
            f"We received a request to reset your SourceMate password. Click the button "
            f"below within {ttl_minutes} minutes to set a new password (single-use link):"
        ),
        button_label="Reset Password",
        action_url=reset_url,
        html_footer="If you did not request this, you can safely ignore this email.",
        recipient_name=recipient_name,
        settings=settings,
    )


def send_verification_email(
    to_email: str,
    recipient_name: str,
    verify_url: str,
    ttl_minutes: int,
    settings: EmailSettings | None = None,
) -> None:
    """Send a time-limited, single-use signup email verification link via SMTP."""
    display_name = recipient_name.strip() or "there"
    plain_body = (
        f"Hi {display_name},\n\n"
        "Welcome to SourceMate! Please verify your email address before logging in.\n"
        f"Click the single-use link below within {ttl_minutes} minutes:\n\n"
        f"{verify_url}\n\n"
        "If you did not create a SourceMate account, you can safely ignore this email.\n"
    )
    _send_action_email(
        to_email=to_email,
        subject="Verify your SourceMate email address",
        plain_body=plain_body,
        html_intro=(
            f"Welcome to SourceMate! Click the button below within {ttl_minutes} minutes "
            "to verify your email address and activate your account:"
        ),
        button_label="Verify Email",
        action_url=verify_url,
        html_footer="If you did not create this account, you can safely ignore this email.",
        recipient_name=recipient_name,
        settings=settings,
    )
