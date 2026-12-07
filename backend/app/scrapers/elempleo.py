"""Elempleo.com. Misma estrategia: lista de resultados + JSON-LD en el detalle."""

from urllib.parse import quote_plus, urljoin

from app.core.logging import get_logger
from app.scrapers.base import JobPosting, Scraper, extract_jsonld_jobposting, jobposting_from_jsonld
from app.scrapers.browser import browser_context, polite_pause

log = get_logger(__name__)
BASE = "https://www.elempleo.com"


class ElempleoScraper(Scraper):
    name = "elempleo"
    LINK_SELECTOR = "a.js-offer-title, .result-item a[href*='/ofertas-trabajo/'], a[href*='/co/ofertas-trabajo/']"

    def search_url(self, query: str, page: int) -> str:
        return f"{BASE}/co/ofertas-empleo/?trabajo={quote_plus(query)}&ubicacion=antioquia&PageNumber={page}"

    async def search(self, queries: list[str], max_pages: int) -> list[JobPosting]:
        results: dict[str, JobPosting] = {}
        async with browser_context() as ctx:
            page = await ctx.new_page()
            links: list[str] = []
            for q in queries:
                for p in range(1, max_pages + 1):
                    await page.goto(self.search_url(q, p), wait_until="networkidle", timeout=60_000)
                    hrefs = await page.eval_on_selector_all(self.LINK_SELECTOR, "els => els.map(e => e.getAttribute('href'))")
                    new = [urljoin(BASE, h.split("?")[0]) for h in hrefs if h]
                    links += new
                    await polite_pause()
                    if not new:
                        break
            for url in dict.fromkeys(links):
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
                    data = extract_jsonld_jobposting(await page.content())
                    if data:
                        job = jobposting_from_jsonld(self.name, url, data)
                        if job.title:
                            results[url] = job
                except Exception as exc:
                    log.warning("elempleo_detail_failed", url=url, error=str(exc))
                await polite_pause()
        return list(results.values())
