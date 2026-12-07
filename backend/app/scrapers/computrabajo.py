"""Computrabajo Colombia. Lista resultados por búsqueda y lee el detalle (JSON-LD) de cada vacante."""

from urllib.parse import quote, urljoin

from app.core.logging import get_logger
from app.scrapers.base import JobPosting, Scraper, extract_jsonld_jobposting, jobposting_from_jsonld
from app.scrapers.browser import browser_context, polite_pause

log = get_logger(__name__)
BASE = "https://co.computrabajo.com"


class ComputrabajoScraper(Scraper):
    name = "computrabajo"
    # Selectores de la lista de resultados. Si el portal cambia su HTML, ajusta aquí.
    LINK_SELECTOR = "article a.js-o-link, article h2 a, a[href*='/ofertas-de-trabajo/oferta-de-trabajo']"

    def search_url(self, query: str, page: int) -> str:
        slug = quote(query.replace(" ", "-"))
        return f"{BASE}/trabajo-de-{slug}-en-antioquia?p={page}"

    async def search(self, queries: list[str], max_pages: int) -> list[JobPosting]:
        results: dict[str, JobPosting] = {}
        async with browser_context() as ctx:
            page = await ctx.new_page()
            links: list[str] = []
            for q in queries:
                for p in range(1, max_pages + 1):
                    await page.goto(self.search_url(q, p), wait_until="domcontentloaded", timeout=45_000)
                    hrefs = await page.eval_on_selector_all(self.LINK_SELECTOR, "els => els.map(e => e.getAttribute('href'))")
                    new = [urljoin(BASE, h.split("#")[0]) for h in hrefs if h]
                    links += new
                    await polite_pause()
                    if not new:
                        break
            for url in dict.fromkeys(links):
                if url in results:
                    continue
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
                    data = extract_jsonld_jobposting(await page.content())
                    if data:
                        job = jobposting_from_jsonld(self.name, url, data)
                        if job.title:
                            results[url] = job
                except Exception as exc:  # una vacante rota no detiene la búsqueda
                    log.warning("computrabajo_detail_failed", url=url, error=str(exc))
                await polite_pause()
        return list(results.values())
