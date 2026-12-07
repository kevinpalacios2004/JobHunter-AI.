"""Capa de IA intercambiable: Gemini (tiene plan gratis) o Claude.

LLM_PROVIDER=auto usa Gemini si hay GEMINI_API_KEY, si no Claude si hay ANTHROPIC_API_KEY.
Ambos devuelven un objeto Pydantic validado o None (y el sistema cae al modo heurístico)."""

import asyncio

import anthropic
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)


def active_provider() -> str | None:
    s = get_settings()
    choice = s.llm_provider.lower()
    if choice == "gemini" or (choice == "auto" and s.gemini_api_key):
        return "gemini" if s.gemini_api_key else None
    if choice in ("claude", "auto") and s.anthropic_api_key:
        return "claude"
    return None


def engine_label() -> str:
    s = get_settings()
    provider = active_provider()
    return f"gemini:{s.gemini_model}" if provider == "gemini" else f"claude:{s.claude_model}" if provider else "heuristico"


# El plan gratis de Gemini limita las solicitudes por minuto: se espacian las llamadas
# y, si aun así llega un 429, se espera y se reintenta una vez.
_gemini_lock = asyncio.Lock()
_gemini_last_call = 0.0


async def _gemini_pace() -> None:
    global _gemini_last_call
    async with _gemini_lock:
        loop = asyncio.get_running_loop()
        wait = _gemini_last_call + get_settings().gemini_min_interval_seconds - loop.time()
        if wait > 0:
            await asyncio.sleep(wait)
        _gemini_last_call = loop.time()


async def _gemini[T: BaseModel](system: str, user: str, schema: type[T]) -> T | None:
    s = get_settings()
    client = genai.Client(api_key=s.gemini_api_key)
    config = genai_types.GenerateContentConfig(
        system_instruction=system,
        response_mime_type="application/json",
        response_json_schema=schema.model_json_schema(),
    )
    resp = None
    for attempt in range(2):
        await _gemini_pace()
        try:
            resp = await asyncio.wait_for(
                client.aio.models.generate_content(model=s.gemini_model, contents=user, config=config), timeout=90
            )
            break
        except TimeoutError:
            log.warning("gemini_timeout", model=s.gemini_model)
            return None
        except genai_errors.ClientError as exc:  # 4xx: clave inválida, cuota del plan gratis agotada (429)...
            if exc.code == 429 and attempt == 0:
                log.info("gemini_rate_limited_retrying")
                await asyncio.sleep(s.gemini_retry_after_seconds)
                continue
            log.warning("gemini_client_error", code=exc.code, message=str(exc)[:300])
            return None
        except genai_errors.APIError as exc:  # 5xx: "high demand" suele pasar en segundos
            if getattr(exc, "code", None) in (500, 503) and attempt == 0:
                await asyncio.sleep(5)
                continue
            log.error("gemini_api_error", code=getattr(exc, "code", None), message=str(exc)[:300])
            return None
    if resp is None:
        return None
    try:
        return schema.model_validate_json(resp.text or "")
    except ValidationError as exc:
        log.warning("gemini_invalid_json", error=str(exc)[:300])
        return None


async def _claude[T: BaseModel](system: str, user: str, schema: type[T]) -> T | None:
    s = get_settings()
    client = anthropic.AsyncAnthropic(api_key=s.anthropic_api_key)
    try:
        async with client.beta.messages.stream(
            model=s.claude_model,
            max_tokens=32000,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_format=schema,
            output_config={"effort": s.claude_effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as stream:
            message = await stream.get_final_message()
    except anthropic.RateLimitError:
        log.warning("claude_rate_limited")
        return None
    except anthropic.APIStatusError as exc:
        log.error("claude_api_error", status=exc.status_code)
        return None
    except anthropic.APIConnectionError:
        log.error("claude_connection_error")
        return None
    if message.stop_reason == "refusal" or message.parsed_output is None:
        log.warning("claude_no_output", stop_reason=message.stop_reason)
        return None
    return message.parsed_output


async def transcribe(audio: bytes, mime_type: str = "audio/ogg") -> str | None:
    """Transcribe una nota de voz con Gemini (las notas de Telegram son OGG/Opus). Solo Gemini acepta audio aquí."""
    s = get_settings()
    if active_provider() != "gemini":
        return None
    client = genai.Client(api_key=s.gemini_api_key)
    contents = [
        genai_types.Part.from_bytes(data=audio, mime_type=mime_type),
        "Transcribe literalmente esta nota de voz en español. Devuelve solo el texto, sin comentarios.",
    ]
    for attempt in range(2):
        await _gemini_pace()
        try:
            resp = await asyncio.wait_for(
                client.aio.models.generate_content(model=s.gemini_model, contents=contents), timeout=90
            )
            return (resp.text or "").strip() or None
        except TimeoutError:
            log.warning("gemini_transcribe_timeout")
            return None
        except genai_errors.ClientError as exc:
            if exc.code == 429 and attempt == 0:
                await asyncio.sleep(s.gemini_retry_after_seconds)
                continue
            log.warning("gemini_transcribe_error", code=exc.code, message=str(exc)[:300])
            return None
        except genai_errors.APIError as exc:
            if getattr(exc, "code", None) in (500, 503) and attempt == 0:
                await asyncio.sleep(5)
                continue
            log.error("gemini_transcribe_api_error", code=getattr(exc, "code", None), message=str(exc)[:300])
            return None
    return None


async def structured[T: BaseModel](system: str, user: str, schema: type[T]) -> T | None:
    provider = active_provider()
    if provider == "gemini":
        return await _gemini(system, user, schema)
    if provider == "claude":
        return await _claude(system, user, schema)
    return None
