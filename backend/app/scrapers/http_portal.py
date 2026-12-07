"""Scraper genérico para portales que sirven HTML estático: lista de resultados + JSON-LD en el detalle.

Se usa httpx en lugar de un navegador: Computrabajo y Elempleo entregan las ofertas en el HTML,
y Chromium no cabe en los 512 MB del plan gratis de Render."""

import asyncio
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from app.core.config import get_settings
from app.core.logging import get_logger
from app.scrapers.base import (
    USER_AGENT,
    JobPosting,
    Scraper,
    extract_jsonld_jobposting,
    jobposting_from_jsonld,
)

log = get_logger(__name__)


class HttpPortalScraper(Scraper):
    base_url: str = ""
    link_prefixes: tuple[str, ...] = ()
    max_details_per_run: int = 60

    def search_url(self, query: str, page: int) -> str:
        raise NotImplementedError

    def extract_links(self, html: str) -> list[str]:
        soup = BeautifulSoup(html, "html.parser")
        out: list[str] = []
        for a in soup.find_all("a", href=True):
            href = a["href"].split("#")[0].split("?")[0]
            if href.startswith(self.link_prefixes):
                out.append(urljoin(self.base_url, href))
        return list(dict.fromkeys(out))

    async def search(self, queries: list[str], max_pages: int) -> list[JobPosting]:
        delay = get_settings().scraper_delay_seconds
        headers = {"User-Agent": USER_AGENT, "Accept-Language": "es-CO,es;q=0.9"}
        results: dict[str, JobPosting] = {}
        async with httpx.AsyncClient(timeout=30, headers=headers, follow_redirects=True) as client:
            links: list[str] = []
            for q in queries:
                for p in range(1, max_pages + 1):
                    resp = await client.get(self.search_url(q, p))
                    resp.raise_for_status()
                    new = self.extract_links(resp.text)
                    links += new
                    await asyncio.sleep(delay)
                    if not new:
                        break
            for url in list(dict.fromkeys(links))[: self.max_details_per_run]:
                try:
                    resp = await client.get(url)
                    resp.raise_for_status()
                    data = extract_jsonld_jobposting(resp.text)
                    if data:
                        job = jobposting_from_jsonld(self.name, url, data)
                        if job.title:
                            if job.company.upper() in ("CONFIDENTIAL", "CONFIDENCIAL"):
                                job.company = "Confidencial"
                            results[url] = job
                except httpx.HTTPError as exc:
                    log.warning("detail_failed", source=self.name, url=url, error=str(exc))
                await asyncio.sleep(delay)
        return list(results.values())
