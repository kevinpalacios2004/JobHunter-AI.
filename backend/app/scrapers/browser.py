"""Navegador Playwright compartido, con pausas entre páginas para no sobrecargar los portales."""

import asyncio
from contextlib import asynccontextmanager

from playwright.async_api import Browser, async_playwright

from app.core.config import get_settings
from app.scrapers.base import USER_AGENT


@asynccontextmanager
async def browser_context():
    async with async_playwright() as p:
        browser: Browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        context = await browser.new_context(user_agent=USER_AGENT, locale="es-CO")
        # No se descargan imágenes ni fuentes: menos carga para el portal y menos memoria
        await context.route(
            "**/*", lambda route: route.abort() if route.request.resource_type in {"image", "font", "media"} else route.continue_()
        )
        try:
            yield context
        finally:
            await context.close()
            await browser.close()


async def polite_pause() -> None:
    await asyncio.sleep(get_settings().scraper_delay_seconds)
