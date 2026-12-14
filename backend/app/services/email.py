"""Email channel. Uses SMTP when configured; otherwise the message is recorded as `simulated`."""
import smtplib
from email.message import EmailMessage

from app.core.config import settings
from app.services.whatsapp import SendResult


def send_email(to: str | None, subject: str, body: str) -> SendResult:
    if not to:
        return SendResult(status="failed", provider="none", error="Recipient has no email")
    if not settings.SMTP_HOST:
        return SendResult(status="simulated", provider="email_simulator", provider_message_id=None)
    msg = EmailMessage()
    msg["From"] = settings.SMTP_FROM
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        if settings.SMTP_PORT == 465:
            client = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20)
        else:
            client = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20)
        with client as smtp:
            smtp.ehlo()
            if not isinstance(smtp, smtplib.SMTP_SSL):
                if smtp.has_extn("starttls"):
                    smtp.starttls()
                    smtp.ehlo()
                elif settings.SMTP_USER:
                    # never send credentials in clear text
                    return SendResult(status="failed", provider="smtp", error="SMTP server does not offer STARTTLS; refusing to send credentials", retryable=False)
            if settings.SMTP_USER:
                smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD or "")
            smtp.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        return SendResult(status="failed", provider="smtp", error=str(exc), retryable=True)
    # "sent" means the SMTP server accepted the message; there is no delivery receipt for email.
    return SendResult(status="sent", provider="smtp")
