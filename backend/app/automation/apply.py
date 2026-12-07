"""Postulación asistida con Playwright (módulo 5).

Seguridad: solo se ejecuta después de que tocas POSTULARME y luego ENVIAR en Telegram,
y solo si AUTO_APPLY_ENABLED=true. Si el formulario tiene campos que no sabe llenar,
se detiene ANTES de enviar y te manda una captura para que termines a mano.

Para portales con login (Computrabajo, Elempleo) guarda tu sesión una vez con:
    python -m app.automation.login computrabajo
"""

from dataclasses import dataclass
from pathlib import Path

from playwright.async_api import Page, async_playwright

from app.core.config import get_settings
from app.core.logging import get_logger
from app.services.profile import get_profile

log = get_logger(__name__)

APPLY_BUTTON_TEXTS = ["Postularme", "Postúlate", "Aplicar", "Inscribirme", "Aplicar a esta oferta", "Apply"]
SUBMIT_BUTTON_TEXTS = ["Enviar postulación", "Enviar", "Confirmar", "Finalizar", "Submit application", "Submit"]
SUPPORTED_SOURCES = {"computrabajo", "elempleo", "torre"}


@dataclass
class ApplyResult:
    submitted: bool
    reason: str
    screenshot: str | None = None


def faq_answers() -> dict[str, str]:
    p = get_profile()
    first, *rest = p.name.split(" ")
    return {
        "nombre": first, "first": first, "apellido": " ".join(rest[-2:]), "last": " ".join(rest[-2:]),
        "email": p.email, "correo": p.email, "telefono": p.phone, "phone": p.phone, "celular": p.phone,
        "ciudad": "Envigado", "city": "Envigado", "linkedin": p.linkedin,
        "salario": "A convenir", "aspiracion": "A convenir", "disponibilidad": "Inmediata",
    }


async def _fill_known_fields(page: Page, cv_path: str) -> list[str]:
    """Llena los campos que reconoce y devuelve los requeridos que quedaron vacíos."""
    answers = faq_answers()
    for el in await page.query_selector_all("input:not([type=hidden]):not([type=file]):not([type=checkbox]), textarea"):
        key = " ".join(filter(None, [await el.get_attribute(a) or "" for a in ("name", "id", "placeholder", "aria-label")])).lower()
        if await el.input_value():
            continue
        for hint, value in answers.items():
            if hint in key and value:
                await el.fill(value)
                break
    for file_input in await page.query_selector_all("input[type=file]"):
        await file_input.set_input_files(cv_path)
    missing = []
    for el in await page.query_selector_all("[required]"):
        tag = await el.evaluate("e => e.tagName.toLowerCase()")
        if tag in ("input", "textarea", "select") and not await el.input_value():
            missing.append((await el.get_attribute("name")) or (await el.get_attribute("id")) or tag)
    return missing


async def _click_by_text(page: Page, texts: list[str]) -> bool:
    for t in texts:
        loc = page.get_by_role("button", name=t).or_(page.get_by_role("link", name=t))
        if await loc.count():
            await loc.first.click()
            await page.wait_for_load_state("domcontentloaded")
            return True
    return False


async def assisted_apply(url: str, source: str, cv_path: str, job_id: int) -> ApplyResult:
    settings = get_settings()
    if not settings.auto_apply_enabled:
        return ApplyResult(False, "AUTO_APPLY_ENABLED=false: postula con el enlace y marca la vacante como enviada.")
    if source not in SUPPORTED_SOURCES:
        return ApplyResult(False, f"{source} no permite postulación automatizada; usa el enlace.")
    storage = Path(settings.playwright_storage_dir) / f"{source}.json"
    shot = str(Path(settings.documents_dir) / f"job_{job_id}" / "postulacion.png")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox"])
        context = await browser.new_context(storage_state=str(storage) if storage.exists() else None, locale="es-CO")
        page = await context.new_page()
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=60_000)
            if not await _click_by_text(page, APPLY_BUTTON_TEXTS):
                await page.screenshot(path=shot, full_page=True)
                return ApplyResult(False, "No encontré el botón de postulación.", shot)
            if "login" in page.url or "ingresar" in page.url:
                await page.screenshot(path=shot)
                return ApplyResult(False, f"La sesión de {source} no está guardada o expiró.", shot)
            missing = await _fill_known_fields(page, cv_path)
            await page.screenshot(path=shot, full_page=True)
            if missing:
                return ApplyResult(False, f"Campos que debes completar tú: {', '.join(missing[:8])}", shot)
            if not await _click_by_text(page, SUBMIT_BUTTON_TEXTS):
                return ApplyResult(False, "No encontré el botón de envío; revisa la captura.", shot)
            await page.screenshot(path=shot, full_page=True)
            return ApplyResult(True, "Postulación enviada.", shot)
        except Exception as exc:
            log.exception("assisted_apply_failed", url=url)
            return ApplyResult(False, f"Error en el formulario: {type(exc).__name__}", None)
        finally:
            await context.close()
            await browser.close()
