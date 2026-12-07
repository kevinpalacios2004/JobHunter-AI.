"""KPIs del dashboard (módulo 6)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Application, ApplicationStatus, EmailEvent, Job, JobAnalysis, JobStatus


async def dashboard_stats(session: AsyncSession) -> dict:
    count = lambda *w: session.scalar(select(func.count()).select_from(Job).where(*w))  # noqa: E731
    total = await count()
    filtered = await count(Job.status != JobStatus.DISCARDED)
    notified = await count(Job.status.in_([JobStatus.NOTIFIED, JobStatus.APPLYING, JobStatus.APPLIED, JobStatus.IGNORED]))
    applied = await session.scalar(select(func.count()).select_from(Application).where(Application.status != ApplicationStatus.DOCS_READY))
    avg = await session.scalar(select(func.avg(JobAnalysis.score)))
    by_app_status = dict((await session.execute(select(Application.status, func.count()).group_by(Application.status))).all())
    by_email = dict((await session.execute(select(EmailEvent.category, func.count()).group_by(EmailEvent.category))).all())
    target = (await session.execute(
        select(Job.company, func.count()).where(Job.is_target_company.is_(True)).group_by(Job.company).order_by(func.count().desc())
    )).all()
    by_source = (await session.execute(select(Job.source, func.count()).group_by(Job.source))).all()
    since = datetime.now(UTC) - timedelta(days=30)
    day = func.date(Job.found_at)  # funciona en PostgreSQL y SQLite
    per_day = (await session.execute(
        select(day, func.count()).where(Job.found_at >= since).group_by(day).order_by(day)
    )).all()
    buckets: dict[int, int] = {}
    for score in await session.scalars(select(JobAnalysis.score)):
        b = min(90, (score // 10) * 10)
        buckets[b] = buckets.get(b, 0) + 1
    return {
        "total_jobs": total,
        "filtered": filtered,
        "notified": notified,
        "applied": applied or 0,
        "avg_score": round(float(avg), 1) if avg is not None else 0,
        "interviews": by_app_status.get(ApplicationStatus.INTERVIEW, 0) + by_email.get("entrevista", 0),
        "tech_tests": by_app_status.get(ApplicationStatus.TECH_TEST, 0) + by_email.get("prueba", 0),
        "rejections": by_app_status.get(ApplicationStatus.REJECTED, 0) + by_email.get("rechazo", 0),
        "offers": by_app_status.get(ApplicationStatus.OFFER, 0) + by_email.get("oferta", 0),
        "target_companies": [{"company": c, "count": n} for c, n in target],
        "by_source": [{"source": s, "count": n} for s, n in by_source],
        "jobs_per_day": [{"date": str(d), "count": n} for d, n in per_day],
        "score_distribution": [{"bucket": b, "count": n} for b, n in sorted(buckets.items())],
    }
