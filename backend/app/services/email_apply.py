"""Postulación por correo: envía tu hoja de vida al correo que publica la vacante, desde tu Gmail.

Solo se llama cuando tocas POSTULARME en Telegram; ese toque es tu autorización.
"""

import asyncio
import re
import smtplib
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.models import Job, StoredFile
from app.services.profile import get_profile

log = get_logger(__name__)

CV_KEY = "cv_base"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# Correos de los portales o automáticos: escribirles no llega a la empresa.
IGNORED = ("noreply", "no-reply", "no_reply", "donotreply", "notificaciones", "notifications", "mailer-daemon")
IGNORED_DOMAINS = ("computrabajo.com", "elempleo.com", "linkedin.com", "indeed.com", "glassdoor.com", "torre.ai",
                   "example.com", "sentry.io")


def contact_email(job: Job) -> str | None:
    """Primer correo de contacto que aparece en la descripción de la vacante, si hay uno."""
    for match in EMAIL_RE.findall(job.description or ""):
        email = match.strip(".").lower()
        local, _, domain = email.partition("@")
        if any(w in local for w in IGNORED) or any(domain.endswith(d) for d in IGNORED_DOMAINS):
            continue
        if Path(email).suffix in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
            continue
        return email
    return None


async def get_base_cv(session: AsyncSession) -> StoredFile | None:
    return await session.get(StoredFile, CV_KEY)


async def save_base_cv(session: AsyncSession, filename: str, content: bytes) -> None:
    existing = await session.get(StoredFile, CV_KEY)
    if existing:
        existing.filename, existing.content = filename, content
    else:
        session.add(StoredFile(key=CV_KEY, filename=filename, content=content))


def _send_sync(to: str, subject: str, body: str, attachments: list[tuple[str, bytes, str]]) -> None:
    s = get_settings()
    msg = EmailMessage()
    msg["From"] = formataddr((get_profile().name, s.gmail_user))
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    for filename, data, subtype in attachments:
        maintype, _, sub = subtype.partition("/")
        msg.add_attachment(data, maintype=maintype, subtype=sub, filename=filename)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as smtp:
        smtp.login(s.gmail_user, s.gmail_app_password)
        smtp.send_message(msg)  # Gmail guarda una copia en tu carpeta Enviados


async def send_application_email(
    to: str, subject: str, body: str, cv: StoredFile | None, fallback_cv_path: str | None
) -> None:
    s = get_settings()
    if not (s.gmail_user and s.gmail_app_password):
        raise RuntimeError("Falta GMAIL_USER o GMAIL_APP_PASSWORD")
    attachments: list[tuple[str, bytes, str]] = []
    if cv:
        attachments.append((cv.filename, cv.content, "application/pdf"))
    elif fallback_cv_path and Path(fallback_cv_path).exists():
        attachments.append((Path(fallback_cv_path).name, Path(fallback_cv_path).read_bytes(), "application/pdf"))
    else:
        raise RuntimeError("No hay hoja de vida para adjuntar")
    await asyncio.to_thread(_send_sync, to, subject, body, attachments)
    log.info("application_email_sent", to_domain=to.partition("@")[2])
