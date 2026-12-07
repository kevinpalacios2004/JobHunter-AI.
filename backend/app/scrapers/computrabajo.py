"""Computrabajo Colombia: búsqueda en Antioquia + JSON-LD del detalle (verificado dic-2026)."""

from urllib.parse import quote

from app.scrapers.http_portal import HttpPortalScraper


class ComputrabajoScraper(HttpPortalScraper):
    name = "computrabajo"
    base_url = "https://co.computrabajo.com"
    link_prefixes = ("/ofertas-de-trabajo/oferta-de-trabajo", "https://co.computrabajo.com/ofertas-de-trabajo/oferta-de-trabajo")

    def search_url(self, query: str, page: int) -> str:
        return f"{self.base_url}/trabajo-de-{quote(query.replace(' ', '-'))}-en-antioquia?p={page}"
