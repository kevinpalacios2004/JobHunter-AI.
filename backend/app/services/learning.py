"""Aprendizaje continuo (módulo 9): cada POSTULARME o IGNORAR ajusta pesos por empresa y tecnología,
y esos pesos suben o bajan el puntaje de las próximas vacantes."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import FeedbackEvent, Job, Preference
from app.scrapers.base import normalize

DELTAS = {"apply": 1.0, "view_cv": 0.3, "ignore": -0.5}
MAX_BONUS = 15.0


async def _bump(session: AsyncSession, kind: str, value: str, delta: float) -> None:
    value = normalize(value)
    if not value:
        return
    pref = await session.scalar(select(Preference).where(Preference.kind == kind, Preference.value == value))
    if pref is None:
        pref = Preference(kind=kind, value=value, weight=0.0)
        session.add(pref)
    pref.weight = max(-5.0, min(5.0, (pref.weight or 0.0) + delta))


async def record_feedback(session: AsyncSession, job: Job, action: str) -> None:
    session.add(FeedbackEvent(job_id=job.id, action=action))
    delta = DELTAS.get(action, 0.0)
    if delta:
        await _bump(session, "company", job.company, delta)
        skills = job.analysis.skills if job.analysis else []
        for skill in skills[:10]:
            await _bump(session, "skill", skill, delta / 2)


async def learned_bonus(session: AsyncSession, company: str, text: str) -> float:
    prefs = (await session.scalars(select(Preference))).all()
    if not prefs:
        return 0.0
    t, c = normalize(text), normalize(company)
    bonus = 0.0
    for p in prefs:
        if p.kind == "company" and p.value == c:
            bonus += p.weight * 2
        elif p.kind == "skill" and p.value in t:
            bonus += p.weight
    return max(-MAX_BONUS, min(MAX_BONUS, bonus))
