"""Conversación libre en Telegram: responde cualquier pregunta como un asistente humano.

Usa la misma IA que el resto (Gemini gratis o Claude) y le da como contexto tu perfil,
tus estadísticas y las últimas vacantes, para que pueda hablar de tu búsqueda concreta.
"""

from collections import deque
from datetime import datetime
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import Job, JobAnalysis
from app.db.session import SessionLocal
from app.services import llm
from app.services.profile import get_profile
from app.services.stats import dashboard_stats

HISTORY_TURNS = 8
_history: deque[tuple[str, str]] = deque(maxlen=HISTORY_TURNS * 2)

SYSTEM = """Eres JobHunter AI, el asistente personal de búsqueda de empleo de {name}, en Telegram.
Hablas como una persona cercana y profesional: español de Colombia, natural, sin sonar a robot.
Responde cualquier tipo de pregunta (empleo, entrevistas, CV, salarios, electrónica, estudio,
temas generales o simple conversación). Sé directo y breve: 1 a 6 frases salvo que pidan detalle.
Usa el contexto cuando la pregunta sea sobre su búsqueda; no inventes vacantes ni cifras que no estén ahí.
Si no sabes algo o depende de datos actuales que no tienes, dilo con honestidad.
No digas que eres un modelo de lenguaje salvo que te lo pregunten.
Comandos útiles que puedes sugerir: /buscar, /resumen, /informe. Para postularse se usa el botón POSTULARME de cada vacante."""


class ChatReply(BaseModel):
    reply: str = Field(description="Respuesta en texto plano para Telegram, sin Markdown")


async def _context() -> str:
    p = get_profile()
    async with SessionLocal() as session:
        st = await dashboard_stats(session)
        rows = (await session.execute(
            select(Job, JobAnalysis.score).join(JobAnalysis).order_by(Job.id.desc()).limit(12)
        )).all()
    jobs = "\n".join(f"- {j.title} | {j.company} | {j.location or ''} | {score}% | {j.status}" for j, score in rows)
    now = datetime.now(ZoneInfo(get_settings().timezone)).strftime("%A %d/%m/%Y %H:%M")
    return (
        f"Fecha y hora: {now}\n"
        f"Perfil: {p.headline}. {p.location}. {p.availability}.\n"
        f"Habilidades: {', '.join(p.skills[:20])}\nIntereses: {', '.join(p.interests)}\n"
        f"Estadísticas: {st['total_jobs']} vacantes, {st['notified']} notificadas, {st['applied']} postuladas, "
        f"compatibilidad promedio {st['avg_score']}%, entrevistas {st['interviews']}, ofertas {st['offers']}.\n"
        f"Últimas vacantes analizadas (título | empresa | lugar | compatibilidad | estado):\n{jobs or '- ninguna todavía'}"
    )


async def answer(question: str) -> str:
    if not llm.active_provider():
        return "Ahora mismo no tengo la IA activa, así que solo entiendo los comandos /buscar, /resumen e /informe."
    history = "\n".join(f"{who}: {text}" for who, text in _history)
    user = (f"CONTEXTO\n{await _context()}\n\nCONVERSACIÓN RECIENTE\n{history or '(ninguna)'}\n\n"
            f"MENSAJE DE {get_profile().name.split()[0].upper()}\n{question}")
    result = await llm.structured(SYSTEM.format(name=get_profile().name), user, ChatReply)
    if not result or not result.reply.strip():
        return "Uy, no pude pensar la respuesta ahora mismo (puede ser el límite de la IA gratis). Inténtalo en un minuto."
    reply = result.reply.strip()
    _history.extend([("Kevin", question[:1000]), ("Tú", reply[:1000])])
    return reply
