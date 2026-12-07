"""Motor ATS (módulo 2): puntaje heurístico rápido + análisis profundo con Claude.

1. `heuristic_score` es gratis y local; filtra vacantes irrelevantes.
2. `analyze_with_claude` solo corre sobre las que superan el umbral y devuelve
   un análisis estructurado (validado con Pydantic).
"""

import re
from typing import Literal

import anthropic
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.logging import get_logger
from app.scrapers.base import JobPosting, normalize
from app.services.profile import Profile, get_profile

log = get_logger(__name__)

TrackName = Literal["embedded", "automatizacion", "renovables", "telecom"]

# Sinónimos: término del CV -> variantes que aparecen en vacantes
SKILL_SYNONYMS: dict[str, list[str]] = {
    "arduino": ["arduino"],
    "esp32": ["esp32", "esp8266", "espressif"],
    "sistemas embebidos": ["embebido", "embedded", "microcontrolador", "firmware", "stm32", "pic"],
    "electronica de potencia": ["electronica de potencia", "power electronics", "convertidor", "inversor"],
    "pwm": ["pwm", "modulacion por ancho de pulso"],
    "automatizacion": ["automatizacion", "automation", "plc", "scada", "hmi", "control industrial"],
    "energia fotovoltaica": ["fotovoltaic", "solar", "paneles", "photovoltaic"],
    "hidrogeno verde": ["hidrogeno", "hydrogen", "electrolizador"],
    "excel": ["excel", "office", "hojas de calculo"],
    "investigacion": ["investigacion", "i+d", "r&d", "research"],
    "prototipos": ["prototipo", "prototyping", "pcb", "hardware"],
    "iot": ["iot", "internet de las cosas", "mqtt", "lora"],
    "instrumentacion": ["instrumentacion", "sensores", "instrumentation"],
    "telecomunicaciones": ["telecomunicaciones", "telecom", "redes", "rf", "fibra optica"],
}
ROLE_TERMS = ["electronic", "electrónic", "electronica", "electrica", "electrico", "automatiz", "control",
              "instrumentacion", "telecom", "hardware", "firmware", "embebid", "energia", "mantenimiento"]
LEVEL_TERMS = ["practicante", "practica", "aprendiz", "sena", "estudiante", "junior", "trainee", "pasante", "intern"]
SENIOR_TERMS = ["senior", "sr.", "lider", "jefe", "gerente", "director", "manager", "10 anos", "8 anos", "5 anos"]


def detect_track(text: str, profile: Profile | None = None) -> TrackName:
    profile = profile or get_profile()
    t = normalize(text)
    scores = {
        name: sum(len(re.findall(rf"\b{re.escape(normalize(k))}", t)) for k in tr.keywords)
        for name, tr in profile.tracks.items()
    }
    return max(scores, key=scores.get) if any(scores.values()) else "embedded"  # type: ignore[return-value]


def is_target_company(company: str, profile: Profile | None = None) -> bool:
    c = normalize(company)
    return any(normalize(t) == c or f" {normalize(t)} " in f" {c} " for t in (profile or get_profile()).target_companies)


def heuristic_score(job: JobPosting, learned_bonus: float = 0.0, profile: Profile | None = None) -> int:
    profile = profile or get_profile()
    text = normalize(" ".join(filter(None, [job.title, job.description, job.company])))
    title = normalize(job.title)

    skills_hit = sum(1 for variants in SKILL_SYNONYMS.values() if any(v in text for v in variants))
    score = min(40, skills_hit * 8)
    if any(normalize(r) in title for r in ROLE_TERMS):
        score += 20
    if any(lv in title or lv in text[:600] for lv in LEVEL_TERMS):
        score += 15
    if any(s in title for s in SENIOR_TERMS):
        score -= 25
    loc = normalize(" ".join(filter(None, [job.location, job.modality])))
    if any(normalize(x) in loc for x in profile.target_locations) or not loc:
        score += 10
    if is_target_company(job.company, profile):
        score += 15
    score += learned_bonus
    return max(0, min(100, round(score)))


class JobAnalysisResult(BaseModel):
    score: int = Field(ge=0, le=100, description="Compatibilidad 0-100 entre el CV y la vacante")
    track: TrackName
    requirements: list[str]
    skills: list[str] = Field(description="Habilidades técnicas pedidas, normalizadas (p. ej. 'PLC', 'ESP32')")
    experience: str = Field(description="Experiencia pedida, p. ej. 'Sin experiencia' o '2 años'")
    salary: str | None
    location: str | None
    modality: Literal["Presencial", "Híbrido", "Remoto", "No especificada"]
    strengths: list[str]
    weaknesses: list[str]
    missing_keywords: list[str] = Field(description="Palabras clave ATS de la vacante que faltan en el CV")
    recommendations: list[str]


SYSTEM_PROMPT = """Eres un reclutador técnico y experto en sistemas ATS del sector eléctrico, electrónico y de \
automatización en Colombia. Evalúas con honestidad la compatibilidad entre un candidato y una vacante.

Criterios del puntaje:
- 85-100: cumple casi todo y el nivel (practicante, aprendiz o junior) encaja.
- 60-84: buen encaje con brechas que se cierran con el CV o una preparación corta.
- 35-59: encaje parcial; pide experiencia o tecnologías que el candidato no tiene.
- 0-34: otra área o nivel senior.
No inventes experiencia del candidato. Responde en español."""


async def analyze_with_claude(job: JobPosting, profile: Profile | None = None) -> JobAnalysisResult | None:
    settings = get_settings()
    if not settings.ai_enabled:
        return None
    profile = profile or get_profile()
    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    user = (
        f"<cv>\n{profile.as_cv_text()}\n</cv>\n\n"
        f"<vacante>\nCargo: {job.title}\nEmpresa: {job.company}\nUbicación: {job.location}\n"
        f"Modalidad: {job.modality}\nSalario: {job.salary_text}\n\n{(job.description or '')[:12000]}\n</vacante>\n\n"
        "Extrae los datos de la vacante y evalúa la compatibilidad con el CV."
    )
    try:
        response = await client.beta.messages.parse(
            model=settings.claude_model,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user}],
            output_format=JobAnalysisResult,
            output_config={"effort": settings.claude_effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.RateLimitError:
        log.warning("claude_rate_limited", job=job.url)
        return None
    except anthropic.APIStatusError as exc:
        log.error("claude_api_error", status=exc.status_code, job=job.url)
        return None
    except anthropic.APIConnectionError:
        log.error("claude_connection_error", job=job.url)
        return None
    if response.stop_reason == "refusal" or response.parsed_output is None:
        log.warning("claude_no_output", stop_reason=response.stop_reason, job=job.url)
        return None
    return response.parsed_output


def heuristic_analysis(job: JobPosting, score: int, profile: Profile | None = None) -> JobAnalysisResult:
    """Análisis de respaldo cuando no hay API key de Claude o la llamada falla."""
    profile = profile or get_profile()
    text = normalize(" ".join(filter(None, [job.title, job.description])))
    have = [k for k, v in SKILL_SYNONYMS.items() if any(x in text for x in v)]
    track = detect_track(text, profile)
    cv = normalize(profile.as_cv_text())
    missing = [k for k in profile.tracks[track].keywords if normalize(k) in text and normalize(k) not in cv][:8]
    return JobAnalysisResult(
        score=score,
        track=track,
        requirements=[],
        skills=have,
        experience="No especificada",
        salary=job.salary_text,
        location=job.location,
        modality=job.modality or "No especificada",  # type: ignore[arg-type]
        strengths=[f"Coincide en: {', '.join(have)}"] if have else [],
        weaknesses=[],
        missing_keywords=missing,
        recommendations=["Configura ANTHROPIC_API_KEY para un análisis detallado."],
    )
