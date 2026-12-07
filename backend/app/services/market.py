"""Inteligencia de mercado (módulo 8): informe semanal a partir de las vacantes guardadas."""

from collections import Counter
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.logging import get_logger
from app.db.models import Job
from app.db.session import SessionLocal
from app.scrapers.base import normalize

log = get_logger(__name__)

SECTORS = {
    "Electrónica / Embebidos": ["embebid", "firmware", "electronic", "hardware", "pcb"],
    "Automatización": ["automatiz", "plc", "scada", "control", "instrumentac"],
    "IoT": ["iot", "internet de las cosas", "mqtt", "esp32"],
    "Energía": ["energia", "solar", "fotovolt", "renovable", "subestac", "hidrogeno", "electric"],
    "Telecomunicaciones": ["telecom", "redes", "fibra", "rf"],
}


async def build_weekly_report(days: int = 7) -> str:
    since = datetime.now(UTC) - timedelta(days=days)
    async with SessionLocal() as s:
        jobs = (await s.scalars(select(Job).where(Job.found_at >= since))).all()
        prev = (await s.scalars(select(Job).where(Job.found_at >= since - timedelta(days=days), Job.found_at < since))).all()
    if not jobs:
        return "📈 <b>Informe semanal</b>\nNo hubo vacantes nuevas esta semana."
    companies = Counter(j.company for j in jobs if j.company != "Confidencial").most_common(5)
    skills = Counter(sk for j in jobs if j.analysis for sk in j.analysis.skills).most_common(10)
    salaries = [j.salary_min for j in jobs if j.salary_min]
    avg_salary = sum(salaries) / len(salaries) if salaries else None

    def sector_counts(js):
        c = Counter()
        for j in js:
            t = normalize(f"{j.title} {j.description or ''}")
            for name, kws in SECTORS.items():
                if any(k in t for k in kws):
                    c[name] += 1
        return c

    now_c, prev_c = sector_counts(jobs), sector_counts(prev)
    trend = lambda n: "↑" if now_c[n] > prev_c[n] else "↓" if now_c[n] < prev_c[n] else "="  # noqa: E731
    lines = [f"📈 <b>Informe semanal de mercado</b> ({len(jobs)} vacantes nuevas)", "", "🏢 <b>Empresas que más publican</b>"]
    lines += [f"• {c}: {n}" for c, n in companies] or ["• Sin datos"]
    lines += ["", "🛠️ <b>Habilidades más pedidas</b>"] + ([f"• {s}: {n}" for s, n in skills] or ["• Sin análisis todavía"])
    lines += ["", "💰 <b>Salario promedio publicado</b>",
              f"• ${avg_salary:,.0f} COP ({len(salaries)} vacantes con salario)".replace(",", ".") if avg_salary else "• Pocas vacantes publican salario"]
    lines += ["", "📊 <b>Tendencias por sector</b> (vs. semana anterior)"]
    lines += [f"• {n}: {now_c[n]} {trend(n)}" for n in SECTORS]
    return "\n".join(lines)


async def send_weekly_report() -> None:
    from app.telegram.bot import send_text

    await send_text(await build_weekly_report())
