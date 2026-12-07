"""Orquestación del módulo 1 + 2 + 4: buscar -> deduplicar -> puntuar -> analizar -> notificar."""

import asyncio
from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.models import Job, JobAnalysis, JobStatus, SearchRun
from app.db.session import SessionLocal
from app.scrapers.base import JobPosting, parse_salary
from app.scrapers.registry import get_scrapers
from app.services import ats, llm, preferences
from app.services.learning import learned_bonus

log = get_logger(__name__)
_run_lock = asyncio.Lock()


async def save_new_jobs(session: AsyncSession, postings: list[JobPosting]) -> list[Job]:
    new_jobs: list[Job] = []
    seen: set[str] = set()
    for p in postings:
        if not p.title or p.url in seen or p.fingerprint in seen:
            continue
        seen.update({p.url, p.fingerprint})
        exists = await session.scalar(select(Job.id).where(or_(Job.url == p.url, Job.fingerprint == p.fingerprint)))
        if exists:
            continue
        lo, hi = parse_salary(p.salary_text)
        bonus = await learned_bonus(session, p.company, f"{p.title} {p.description or ''}")
        job = Job(
            source=p.source, external_id=p.external_id, url=p.url, fingerprint=p.fingerprint, title=p.title[:300],
            company=(p.company or "Confidencial")[:200], location=p.location, modality=p.modality,
            salary_text=p.salary_text, salary_min=lo, salary_max=hi, description=p.description,
            posted_at=p.posted_at, is_target_company=ats.is_target_company(p.company or ""),
            heuristic_score=ats.heuristic_score(p, bonus),
        )
        session.add(job)
        new_jobs.append(job)
    await session.flush()
    return new_jobs


def _posting(job: Job) -> JobPosting:
    return JobPosting(source=job.source, url=job.url, title=job.title, company=job.company, location=job.location,
                      modality=job.modality, salary_text=job.salary_text, description=job.description)


async def analyze_job(session: AsyncSession, job: Job) -> JobAnalysis:
    settings = get_settings()
    result = None
    if job.heuristic_score >= settings.ai_prefilter_min_score or job.is_target_company:
        result = await ats.analyze_with_ai(_posting(job))
    engine = llm.engine_label() if result else "heuristico"
    result = result or ats.heuristic_analysis(_posting(job), job.heuristic_score)
    # El aprendizaje ajusta el puntaje de Claude también
    bonus = await learned_bonus(session, job.company, f"{job.title} {job.description or ''}")
    score = max(0, min(100, round(result.score + (bonus if engine != "heuristico" else 0))))
    if result.modality and result.modality != "No especificada" and not job.modality:
        job.modality = result.modality
    if result.salary and not job.salary_text:
        job.salary_text = result.salary
        job.salary_min, job.salary_max = parse_salary(result.salary)
    analysis = JobAnalysis(
        job_id=job.id, score=score, track=result.track, requirements=result.requirements, skills=result.skills,
        experience=result.experience, strengths=result.strengths, weaknesses=result.weaknesses,
        missing_keywords=result.missing_keywords, recommendations=result.recommendations, engine=engine,
    )
    session.add(analysis)
    await session.flush()
    await session.refresh(job, ["analysis"])
    return analysis


async def run_source(scraper, queries: list[str], max_pages: int) -> list[JobPosting]:
    async with SessionLocal() as session:
        run = SearchRun(source=scraper.name)
        session.add(run)
        await session.commit()
        try:
            postings = await scraper.search(queries, max_pages)
            run.found = len(postings)
            log.info("scraper_done", source=scraper.name, found=len(postings))
            return postings
        except Exception as exc:  # una fuente caída no detiene las demás
            run.error = f"{type(exc).__name__}: {exc}"[:2000]
            log.exception("scraper_failed", source=scraper.name)
            return []
        finally:
            run.finished_at = datetime.now(UTC)
            await session.commit()


async def run_search_cycle() -> dict:
    """Un ciclo completo. Protegido con un lock para que dos ciclos no se pisen."""
    if _run_lock.locked():
        return {"skipped": True}
    async with _run_lock:
        from app.telegram.bot import notify_job  # import tardío para evitar ciclos

        settings = get_settings()
        found = new = notified = 0
        async with SessionLocal() as session:
            queries = await preferences.search_queries(session)
            min_score = await preferences.notify_min_score(session)
        # Se guarda tras cada fuente: si el servidor se reinicia o se duerme a mitad
        # del ciclo, lo ya encontrado no se pierde y se analiza en el siguiente ciclo.
        for scraper in get_scrapers(settings.enabled_sources):
            postings = await run_source(scraper, queries, settings.scraper_max_pages)
            found += len(postings)
            async with SessionLocal() as session:
                new += len(await save_new_jobs(session, postings))
                await session.commit()

        async with SessionLocal() as session:
            pending = (await session.scalars(
                select(Job).outerjoin(JobAnalysis).where(JobAnalysis.id.is_(None), Job.status == JobStatus.NEW)
                .order_by(Job.id)
            )).all()
            for job in pending:
                analysis = await analyze_job(session, job)
                if analysis.score >= min_score or (job.is_target_company and analysis.score >= 40):
                    if await notify_job(job):
                        job.status = JobStatus.NOTIFIED
                        notified += 1
                else:
                    job.status = JobStatus.DISCARDED
                await session.commit()
        summary = {"found": found, "new": new, "analyzed": len(pending), "notified": notified}
        log.info("search_cycle_done", **summary)
        return summary
