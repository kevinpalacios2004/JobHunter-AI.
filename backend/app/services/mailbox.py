"""Lectura de Gmail por IMAP (contraseña de aplicación). Solo lectura: nunca envía ni borra correos."""

import asyncio
import email
import imaplib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.header import decode_header, make_header
from email.utils import parseaddr, parsedate_to_datetime

from bs4 import BeautifulSoup

from app.core.config import get_settings


@dataclass
class MailMessage:
    message_id: str
    sender: str
    subject: str
    received_at: datetime
    text: str
    html: str


def _decode(value: str | None) -> str:
    return str(make_header(decode_header(value))) if value else ""


def _parse(raw: bytes) -> MailMessage:
    msg = email.message_from_bytes(raw)
    text, html = "", ""
    for part in msg.walk() if msg.is_multipart() else [msg]:
        ctype = part.get_content_type()
        payload = part.get_payload(decode=True)
        if not payload:
            continue
        decoded = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        if ctype == "text/plain" and not text:
            text = decoded
        elif ctype == "text/html" and not html:
            html = decoded
    if not text and html:
        text = BeautifulSoup(html, "html.parser").get_text(" ", strip=True)
    try:
        received = parsedate_to_datetime(msg.get("Date"))
    except (TypeError, ValueError):
        received = datetime.now(UTC)
    return MailMessage(
        message_id=msg.get("Message-ID", "").strip() or f"{msg.get('Date')}-{msg.get('Subject')}",
        sender=parseaddr(_decode(msg.get("From")))[1].lower(),
        subject=_decode(msg.get("Subject")),
        received_at=received,
        text=text,
        html=html,
    )


def _fetch_sync(search: str, since_days: int, limit: int) -> list[MailMessage]:
    s = get_settings()
    since = (datetime.now(UTC) - timedelta(days=since_days)).strftime("%d-%b-%Y")
    with imaplib.IMAP4_SSL("imap.gmail.com") as imap:
        imap.login(s.gmail_user, s.gmail_app_password)
        imap.select("INBOX", readonly=True)
        _, data = imap.search(None, f'(SINCE "{since}") {search}'.strip())
        ids = data[0].split()[-limit:]
        out = []
        for mid in ids:
            _, msg_data = imap.fetch(mid, "(BODY.PEEK[])")  # PEEK: no marca como leído
            if msg_data and isinstance(msg_data[0], tuple):
                out.append(_parse(msg_data[0][1]))
        return out


async def fetch_messages(search: str = "", since_days: int = 2, limit: int = 100) -> list[MailMessage]:
    s = get_settings()
    if not (s.gmail_user and s.gmail_app_password):
        return []
    return await asyncio.to_thread(_fetch_sync, search, since_days, limit)
