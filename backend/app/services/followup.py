"""Seguimiento (módulo 7): detecta en Gmail entrevistas, pruebas técnicas, rechazos y mensajes de
reclutadores, y los reenvía a Telegram. Solo lectura."""

import html

from sqlalchemy import select

from app.core.logging import get_logger
from app.db.models import EmailEvent
from app.db.session import SessionLocal
from app.scrapers.base import normalize
from app.scrapers.gmail_alerts import ALERT_SENDERS
from app.services.mailbox import MailMessage, fetch_messages

log = get_logger(__name__)

RULES: list[tuple[str, str, list[str]]] = [
    ("oferta", "🎉 Oferta laboral", ["oferta laboral", "carta oferta", "nos complace ofrecer", "job offer", "bienvenido al equipo"]),
    ("entrevista", "📅 Invitación a entrevista", ["entrevista", "interview", "agendar una reunion", "citacion"]),
    ("prueba", "🧪 Prueba técnica", ["prueba tecnica", "prueba psicotecnica", "assessment", "evaluacion tecnica", "hackerrank", "codility"]),
    ("rechazo", "📭 Respuesta negativa", ["no continuaras", "no fue seleccionad", "otro candidato", "unfortunately", "no avanzar"]),
    ("reclutador", "👤 Mensaje de reclutador", ["proceso de seleccion", "tu postulacion", "tu hoja de vida", "vacante", "recruiter", "talento humano"]),
]
ALERT_ONLY = {s for group in ALERT_SENDERS.values() for s in group}


def classify(msg: MailMessage) -> tuple[str, str] | None:
    if msg.sender in ALERT_ONLY:
        return None
    text = normalize(f"{msg.subject} {msg.text[:3000]}")
    for key, label, kws in RULES:
        if any(k in text for k in kws):
            return key, label
    return None


async def check_inbox() -> int:
    from app.telegram.bot import send_text

    sent = 0
    messages = await fetch_messages(since_days=2, limit=80)
    async with SessionLocal() as session:
        for msg in messages:
            hit = classify(msg)
            if not hit or await session.scalar(select(EmailEvent.id).where(EmailEvent.message_id == msg.message_id)):
                continue
            category, label = hit
            session.add(EmailEvent(message_id=msg.message_id[:500], sender=msg.sender[:300], subject=msg.subject[:500],
                                   category=category, received_at=msg.received_at))
            await session.commit()
            snippet = html.escape(msg.text[:400].strip())
            await send_text(f"<b>{label}</b>\nDe: {html.escape(msg.sender)}\nAsunto: {html.escape(msg.subject)}\n\n{snippet}")
            sent += 1
    log.info("inbox_checked", messages=len(messages), alerts=sent)
    return sent
