"""API REST v1. Todas las rutas exigen X-API-Key excepto /health y el webhook de Telegram."""

import asyncio
import hmac
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import ApplicationOut, ApplicationUpdate, JobDetail, JobOut, Page
from app.core.config import get_settings
from app.core.security import require_api_key
from app.db.models import Application, ApplicationStatus, Job, JobAnalysis, JobStatus
from app.db.session import get_session
from app.services.applications import mark_submitted, prepare_application
from app.services.learning import record_feedback
from app.services.market import build_weekly_report
from app.services.profile import Profile, get_profile
from app.services.stats import dashboard_stats

health = APIRouter(tags=["health"])
api = APIRouter(prefix="/api/v1", dependencies=[Depends(require_api_key)])
telegram = APIRouter(tags=["telegram"])
_tasks: set[asyncio.Task] = set()


@health.get("/health")
async def liveness():
    return {"status": "ok"}


@health.get("/health/ready")
async def readiness(session: AsyncSession = Depends(get_session)):
    await session.execute(text("SELECT 1"))
    return {"status": "ready", "ai": get_settings().ai_enabled, "telegram": get_settings().telegram_enabled}


@api.get("/jobs", response_model=Page[JobOut], tags=["jobs"])
async def list_jobs(
    session: AsyncSession = Depends(get_session),
    status: str | None = None,
    source: str | None = None,
    min_score: int = Query(0, ge=0, le=100),
    target_only: bool = False,
    limit: int = Query(50, le=200),
    offset: int = 0,
):
    q = select(Job).outerjoin(JobAnalysis)
    if status:
        q = q.where(Job.status == status)
    if source:
        q = q.where(Job.source == source)
    if min_score:
        q = q.where(JobAnalysis.score >= min_score)
    if target_only:
        q = q.where(Job.is_target_company.is_(True))
    total = await session.scalar(select(func.count()).select_from(q.subquery()))
    rows = await session.scalars(q.order_by(Job.found_at.desc()).limit(limit).offset(offset))
    return {"items": list(rows), "total": total or 0}


async def _job_or_404(session: AsyncSession, job_id: int) -> Job:
    job = await session.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Vacante no encontrada")
    return job


@api.get("/jobs/{job_id}", response_model=JobDetail, tags=["jobs"])
async def get_job(job_id: int, session: AsyncSession = Depends(get_session)):
    return await _job_or_404(session, job_id)


@api.post("/jobs/{job_id}/ignore", response_model=JobOut, tags=["jobs"])
async def ignore_job(job_id: int, session: AsyncSession = Depends(get_session)):
    job = await _job_or_404(session, job_id)
    job.status = JobStatus.IGNORED
    await record_feedback(session, job, "ignore")
    await session.commit()
    return job


@api.post("/jobs/{job_id}/apply", response_model=ApplicationOut, tags=["applications"])
async def apply_job(job_id: int, session: AsyncSession = Depends(get_session)):
    """Prepara los documentos (equivale a POSTULARME). No envía nada al portal."""
    job = await _job_or_404(session, job_id)
    app = await prepare_application(session, job)
    await session.commit()
    await session.refresh(app, ["job"])
    return app


@api.get("/jobs/{job_id}/documents/{kind}", tags=["applications"])
async def download_document(job_id: int, kind: str, session: AsyncSession = Depends(get_session)):
    app = await session.scalar(select(Application).where(Application.job_id == job_id))
    files = (app.documents or {}).get("files", {}) if app else {}
    if kind not in files or not Path(files[kind]).exists():
        raise HTTPException(404, "Documento no disponible")
    return FileResponse(files[kind], filename=Path(files[kind]).name)


@api.get("/applications", response_model=list[ApplicationOut], tags=["applications"])
async def list_applications(session: AsyncSession = Depends(get_session)):
    return list(await session.scalars(select(Application).order_by(Application.updated_at.desc())))


@api.patch("/applications/{app_id}", response_model=ApplicationOut, tags=["applications"])
async def update_application(app_id: int, body: ApplicationUpdate, session: AsyncSession = Depends(get_session)):
    app = await session.get(Application, app_id)
    if not app:
        raise HTTPException(404, "Postulación no encontrada")
    if body.status not in {s.value for s in ApplicationStatus}:
        raise HTTPException(422, f"Estado inválido. Usa: {[s.value for s in ApplicationStatus]}")
    if body.status == ApplicationStatus.SUBMITTED:
        mark_submitted(app)
    else:
        app.status = body.status
    if body.notes is not None:
        app.notes = body.notes
    await session.commit()
    await session.refresh(app)
    return app


@api.get("/dashboard/stats", tags=["dashboard"])
async def stats(session: AsyncSession = Depends(get_session)):
    return await dashboard_stats(session)


@api.get("/market/report", tags=["dashboard"])
async def market_report():
    return {"html": await build_weekly_report()}


@api.post("/search/run", status_code=202, tags=["jobs"])
async def trigger_search():
    from app.services.pipeline import run_search_cycle

    task = asyncio.create_task(run_search_cycle())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return {"status": "started"}


@api.get("/profile", response_model=Profile, tags=["profile"])
async def profile():
    return get_profile()


@telegram.post("/telegram/webhook", include_in_schema=False)
async def telegram_webhook(request: Request, x_telegram_bot_api_secret_token: str = Header(default="")):
    secret = get_settings().telegram_webhook_secret
    if not secret or not hmac.compare_digest(x_telegram_bot_api_secret_token.encode(), secret.encode()):
        raise HTTPException(403, "Forbidden")
    from app.telegram.bot import process_webhook_update

    # Se responde a Telegram de inmediato; el trabajo pesado (Claude, PDFs) sigue en segundo plano
    task = asyncio.create_task(process_webhook_update(await request.json()))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return {"ok": True}
