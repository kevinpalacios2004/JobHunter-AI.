"""Conversación libre en Telegram: responde cualquier pregunta como un asistente humano.

Usa la misma IA que el resto (Gemini gratis o Claude) y le da como contexto tu perfil,
tus estadísticas y las últimas vacantes, para que pueda hablar de tu búsqueda concreta.
"""

from collections import deque
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import Job, JobAnalysis, JobStatus
from app.db.session import SessionLocal
from app.services import llm, preferences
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
Comandos útiles que puedes sugerir: /buscar, /resumen, /informe.

Además de conversar, puedes ejecutar órdenes. Elige "action":
- "chat": conversación o pregunta normal (por defecto ante la duda).
- "search": buscar vacantes ahora.  "summary": estadísticas.  "report": informe de mercado.
- "ignore_job": descartar una vacante.  "show_cv": su CV optimizado.  "apply_job": quiere postularse.
  Para estas tres pon job_id con el número (#) de la vacante del contexto que mencione; si dice
  "esa", "la última" o no la nombra, usa la última notificada. Si no hay ninguna, usa "chat" y dilo.
- "add_query": agregar una búsqueda (pon query, corta, ej. "ingeniero iot").
- "remove_query": dejar de buscar algo (pon query).  "list_queries": ver las búsquedas actuales.
- "set_min_score": cambiar el puntaje mínimo para avisarle (pon value, 0-100).
En "reply" escribe siempre lo que le dirías (para órdenes, una confirmación corta y natural)."""


Action = Literal["chat", "search", "summary", "report", "ignore_job", "show_cv", "apply_job",
                 "add_query", "remove_query", "list_queries", "set_min_score"]


class BotAction(BaseModel):
    action: Action = "chat"
    reply: str = Field(description="Respuesta en texto plano para Telegram, sin Markdown")
    job_id: int | None = Field(default=None, description="Número (#) de la vacante, para acciones sobre vacantes")
    query: str | None = Field(default=None, description="Texto de búsqueda para add_query o remove_query")
    value: int | None = Field(default=None, description="Puntaje 0-100 para set_min_score")


async def _context() -> str:
    p = get_profile()
    async with SessionLocal() as session:
        st = await dashboard_stats(session)
        rows = (await session.execute(
            select(Job, JobAnalysis.score).join(JobAnalysis).order_by(Job.id.desc()).limit(12)
        )).all()
        notified = (await session.execute(
            select(Job, JobAnalysis.score).join(JobAnalysis)
            .where(Job.status.in_([JobStatus.NOTIFIED, JobStatus.APPLYING])).order_by(Job.id.desc()).limit(10)
        )).all()
        queries = await preferences.search_queries(session)
        min_score = await preferences.notify_min_score(session)
    fmt = lambda r: f"- #{r[0].id} {r[0].title} | {r[0].company} | {r[0].location or ''} | {r[1]}% | {r[0].status}"  # noqa: E731
    jobs = "\n".join(map(fmt, rows))
    last = f"#{notified[0][0].id}" if notified else "ninguna"
    now = datetime.now(ZoneInfo(get_settings().timezone)).strftime("%A %d/%m/%Y %H:%M")
    return (
        f"Fecha y hora: {now}\n"
        f"Perfil: {p.headline}. {p.location}. {p.availability}.\n"
        f"Habilidades: {', '.join(p.skills[:20])}\nIntereses: {', '.join(p.interests)}\n"
        f"Estadísticas: {st['total_jobs']} vacantes, {st['notified']} notificadas, {st['applied']} postuladas, "
        f"compatibilidad promedio {st['avg_score']}%, entrevistas {st['interviews']}, ofertas {st['offers']}.\n"
        f"Búsquedas activas: {', '.join(queries)}\nPuntaje mínimo para avisar: {min_score}%\n"
        f"Vacantes notificadas recientes (la última notificada es {last}):\n"
        f"{chr(10).join(map(fmt, notified)) or '- ninguna'}\n"
        f"Últimas vacantes analizadas:\n{jobs or '- ninguna todavía'}"
    )


async def interpret(message: str) -> BotAction:
    """Entiende el mensaje (texto o voz transcrita): devuelve la orden a ejecutar y la respuesta."""
    if not llm.active_provider():
        return BotAction(reply="Ahora mismo no tengo la IA activa, así que solo entiendo /buscar, /resumen e /informe.")
    history = "\n".join(f"{who}: {text}" for who, text in _history)
    user = (f"CONTEXTO\n{await _context()}\n\nCONVERSACIÓN RECIENTE\n{history or '(ninguna)'}\n\n"
            f"MENSAJE DE {get_profile().name.split()[0].upper()}\n{message}")
    result = await llm.structured(SYSTEM.format(name=get_profile().name), user, BotAction)
    if not result or not result.reply.strip():
        return BotAction(reply="Uy, no pude pensar la respuesta ahora mismo (puede ser el límite de la IA gratis). "
                               "Inténtalo en un minuto.")
    result.reply = result.reply.strip()
    _history.extend([("Kevin", message[:1000]), ("Tú", result.reply[:1000])])
    return result


async def answer(question: str) -> str:
    return (await interpret(question)).reply
