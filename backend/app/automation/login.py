"""Guarda tu sesión de un portal para la postulación asistida. Se ejecuta en TU computador:

    python -m app.automation.login computrabajo

Abre un navegador visible; inicia sesión a mano y presiona Enter en la terminal.
La sesión queda en PLAYWRIGHT_STORAGE_DIR/<portal>.json (no la subas a Git)."""

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

from app.core.config import get_settings

LOGIN_URLS = {
    "computrabajo": "https://candidato.co.computrabajo.com/acceso/",
    "elempleo": "https://www.elempleo.com/co/iniciar-sesion",
    "torre": "https://torre.ai/signin",
}


async def main(portal: str) -> None:
    out = Path(get_settings().playwright_storage_dir)
    out.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(locale="es-CO")
        page = await context.new_page()
        await page.goto(LOGIN_URLS[portal])
        await asyncio.to_thread(input, "Inicia sesión en el navegador y presiona Enter aquí... ")
        await context.storage_state(path=str(out / f"{portal}.json"))
        await browser.close()
    print(f"Sesión guardada en {out / (portal + '.json')}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "computrabajo"))
