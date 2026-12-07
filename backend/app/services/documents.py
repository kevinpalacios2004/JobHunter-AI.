"""Generador de documentos (módulo 3): CV ATS, carta, correo, mensaje de LinkedIn y preparación
de entrevista. Exporta DOCX y PDF."""

import io
import re
from pathlib import Path

import anthropic
from docx import Document
from docx.shared import Pt
from pydantic import BaseModel, Field
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.models import Job
from app.services.profile import Profile, get_profile

log = get_logger(__name__)


class TailoredDocuments(BaseModel):
    cv_summary: str = Field(description="Perfil profesional de 3-4 líneas con palabras clave de la vacante")
    skills: list[str] = Field(description="Habilidades ordenadas por relevancia para la vacante, solo reales")
    experience_bullets: list[str] = Field(description="Logros del CV reescritos con verbos de acción y palabras ATS")
    cover_letter: str
    application_email_subject: str
    application_email_body: str
    linkedin_message: str = Field(description="Máximo 300 caracteres, para el reclutador")
    interview_prep: list[str] = Field(description="Preguntas probables con una guía breve de respuesta")


PROMPT = """Prepara los documentos de postulación de este candidato para la vacante.
Reglas: no inventes experiencia, títulos ni certificaciones; reordena y redacta lo que ya existe usando
las palabras clave de la vacante cuando sean ciertas. Español profesional de Colombia. Enfoque: {track}."""


def fallback_documents(job: Job, profile: Profile) -> TailoredDocuments:
    track = profile.tracks.get(job.analysis.track if job.analysis else "embedded") or next(iter(profile.tracks.values()))
    return TailoredDocuments(
        cv_summary=track.summary,
        skills=profile.skills,
        experience_bullets=[b for e in profile.experience for b in e["bullets"]],
        cover_letter=(
            f"Señores {job.company}:\n\nMe dirijo a ustedes para postularme al cargo de {job.title}. "
            f"{track.summary} {profile.availability}.\n\nQuedo atento a su respuesta.\n\nCordialmente,\n{profile.name}"
        ),
        application_email_subject=f"Postulación: {job.title} - {profile.name}",
        application_email_body=(
            f"Buen día,\n\nAdjunto mi hoja de vida para la vacante {job.title}. {profile.availability}.\n\n"
            f"Cordialmente,\n{profile.name}"
        ),
        linkedin_message=f"Hola, vi la vacante {job.title} en {job.company} y me interesa mucho. "
        f"Soy estudiante de 9.º semestre de Ing. Electrónica. ¿Podría compartirle mi perfil?"[:300],
        interview_prep=["Háblame de tus proyectos con ESP32 y convertidores Buck.", "¿Por qué quieres trabajar en " + job.company + "?"],
    )


async def generate_documents(job: Job, profile: Profile | None = None) -> TailoredDocuments:
    settings = get_settings()
    profile = profile or get_profile()
    if not settings.ai_enabled:
        return fallback_documents(job, profile)
    track_key = job.analysis.track if job.analysis else "embedded"
    analysis = job.analysis
    context = (
        f"<cv>\n{profile.as_cv_text()}\n</cv>\n<vacante>\nCargo: {job.title}\nEmpresa: {job.company}\n"
        f"Ubicación: {job.location}\n{(job.description or '')[:12000]}\n</vacante>\n"
        + (f"<analisis_ats>\nFaltantes: {analysis.missing_keywords}\nFortalezas: {analysis.strengths}\n</analisis_ats>" if analysis else "")
    )
    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    try:
        async with client.beta.messages.stream(
            model=settings.claude_model,
            max_tokens=32000,
            system=PROMPT.format(track=profile.tracks[track_key].label),
            messages=[{"role": "user", "content": context}],
            output_format=TailoredDocuments,
            output_config={"effort": settings.claude_effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as stream:
            message = await stream.get_final_message()
        if message.stop_reason != "refusal" and message.parsed_output:
            return message.parsed_output
        log.warning("documents_no_output", stop_reason=message.stop_reason, job_id=job.id)
    except anthropic.APIError as exc:
        log.error("documents_claude_error", error=str(exc), job_id=job.id)
    return fallback_documents(job, profile)


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", name)[:60]


def cv_docx(profile: Profile, docs: TailoredDocuments) -> bytes:
    d = Document()
    style = d.styles["Normal"]
    style.font.name, style.font.size = "Calibri", Pt(11)  # fuente estándar: los ATS la leen sin problema
    d.add_heading(profile.name, level=0)
    contact = " | ".join(x for x in (profile.location, profile.email, profile.phone, profile.linkedin) if x)
    d.add_paragraph(contact)
    d.add_heading("Perfil profesional", level=1)
    d.add_paragraph(docs.cv_summary)
    d.add_heading("Habilidades técnicas", level=1)
    d.add_paragraph(", ".join(docs.skills))
    d.add_heading("Experiencia y proyectos", level=1)
    for b in docs.experience_bullets:
        d.add_paragraph(b, style="List Bullet")
    d.add_heading("Educación", level=1)
    for e in profile.education:
        d.add_paragraph(" - ".join(x for x in (e.get("degree"), e.get("institution"), e.get("status")) if x))
    d.add_paragraph(profile.availability)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def cv_pdf(profile: Profile, docs: TailoredDocuments) -> bytes:
    buf = io.BytesIO()
    styles = getSampleStyleSheet()
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # noqa: E731
    story = [Paragraph(esc(profile.name), styles["Title"]),
             Paragraph(esc(" | ".join(x for x in (profile.location, profile.email, profile.phone) if x)), styles["Normal"]),
             Spacer(1, 10), Paragraph("Perfil profesional", styles["Heading2"]), Paragraph(esc(docs.cv_summary), styles["Normal"]),
             Paragraph("Habilidades técnicas", styles["Heading2"]), Paragraph(esc(", ".join(docs.skills)), styles["Normal"]),
             Paragraph("Experiencia y proyectos", styles["Heading2"]),
             ListFlowable([ListItem(Paragraph(esc(b), styles["Normal"])) for b in docs.experience_bullets], bulletType="bullet"),
             Paragraph("Educación", styles["Heading2"])]
    for e in profile.education:
        story.append(Paragraph(esc(" - ".join(x for x in (e.get("degree"), e.get("institution"), e.get("status")) if x)), styles["Normal"]))
    story.append(Paragraph(esc(profile.availability), styles["Normal"]))
    SimpleDocTemplate(buf, pagesize=LETTER, title=f"CV {profile.name}").build(story)
    return buf.getvalue()


def text_docx(title: str, body: str) -> bytes:
    d = Document()
    d.add_heading(title, level=1)
    for para in body.split("\n\n"):
        d.add_paragraph(para)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def save_files(job: Job, docs: TailoredDocuments, profile: Profile | None = None) -> dict[str, str]:
    """Guarda los archivos en disco y devuelve sus rutas (para adjuntarlos en Playwright o Telegram)."""
    profile = profile or get_profile()
    folder = Path(get_settings().documents_dir) / f"job_{job.id}"
    folder.mkdir(parents=True, exist_ok=True)
    base = f"CV_{_safe(profile.name)}_{_safe(job.company)}"
    files = {
        "cv_docx": (folder / f"{base}.docx", cv_docx(profile, docs)),
        "cv_pdf": (folder / f"{base}.pdf", cv_pdf(profile, docs)),
        "cover_letter_docx": (folder / f"Carta_{_safe(job.company)}.docx", text_docx("Carta de presentación", docs.cover_letter)),
    }
    for path, content in files.values():
        path.write_bytes(content)
    return {k: str(p) for k, (p, _) in files.items()}


async def get_or_generate(job: Job) -> tuple[TailoredDocuments, dict[str, str]]:
    """Reutiliza los documentos ya generados para la vacante (evita pagar dos veces la misma llamada)."""
    cache = Path(get_settings().documents_dir) / f"job_{job.id}" / "docs.json"
    if cache.exists():
        docs = TailoredDocuments.model_validate_json(cache.read_text(encoding="utf-8"))
    else:
        docs = await generate_documents(job)
    files = save_files(job, docs)
    cache.write_text(docs.model_dump_json(), encoding="utf-8")
    return docs, files
