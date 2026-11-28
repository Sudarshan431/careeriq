"""Minimal outbound email (stdlib smtplib). With no SMTP_HOST configured nothing is sent: the event is
logged (body only in debug) so local development works without a mail server."""
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger(__name__)


def send_email(to: str, subject: str, body: str) -> bool:
    """Returns True if handed to an SMTP server. Never raises: a mail failure must not break the API call."""
    if not settings.smtp_host:
        logger.warning("email_not_sent reason=smtp_not_configured subject=%r", subject)
        if settings.debug:
            logger.info("DEV EMAIL to=%s subject=%s\n%s", to, subject, body)
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.smtp_from, to, subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            if settings.smtp_use_tls:
                smtp.starttls()
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(msg)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.error("email_send_failed subject=%r error=%s", subject, type(exc).__name__)
        return False
