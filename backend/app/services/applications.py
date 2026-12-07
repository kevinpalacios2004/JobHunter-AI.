"""Módulo 5: preparar y registrar postulaciones. Nada se envía sin tu autorización explícita."""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.automation.apply import assisted_apply
from app.db.models import Application, ApplicationStatus, Job, JobStatus
from app.services.documents import get_or_generate
from app.services.learning import record_feedback


async def prepare_application(session: AsyncSession, job: Job) -> Application:
    """Paso 1 tras POSTULARME: genera CV, carta, correo y mensaje de LinkedIn. No envía nada."""
    existing = next((a for a in job.applications), None)
    if existing:
        return existing
    docs, files = await get_or_generate(job)
    app = Application(job_id=job.id, status=ApplicationStatus.DOCS_READY,
                      documents={**docs.model_dump(), "files": files})
    session.add(app)
    job.status = JobStatus.APPLYING
    await record_feedback(session, job, "apply")
    await session.flush()
    await session.refresh(job, ["applications"])
    return app


async def submit_application(session: AsyncSession, app: Application) -> tuple[bool, str, str | None]:
    """Paso 2 (segunda confirmación): intenta enviar con Playwright si está habilitado."""
    job = app.job
    result = await assisted_apply(job.url, job.source, app.documents["files"]["cv_pdf"], job.id)
    if result.submitted:
        mark_submitted(app)
    else:
        app.status = ApplicationStatus.NEEDS_REVIEW
        app.notes = result.reason
    return result.submitted, result.reason, result.screenshot


def mark_submitted(app: Application) -> None:
    app.status = ApplicationStatus.SUBMITTED
    app.submitted_at = datetime.now(UTC)
    app.job.status = JobStatus.APPLIED
