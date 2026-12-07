"""Elempleo.com: búsqueda por palabra clave + JSON-LD del detalle (verificado dic-2026).
El portal no filtra por ciudad en la URL; el filtro de ubicación lo aplica el motor ATS."""

from urllib.parse import quote_plus

from app.scrapers.http_portal import HttpPortalScraper


class ElempleoScraper(HttpPortalScraper):
    name = "elempleo"
    base_url = "https://www.elempleo.com"
    # Solo enlaces propios: así se descartan los botones de compartir (WhatsApp, etc.)
    link_prefixes = ("/co/ofertas-trabajo/", "https://www.elempleo.com/co/ofertas-trabajo/")

    def search_url(self, query: str, page: int) -> str:
        return f"{self.base_url}/co/ofertas-empleo/?trabajo={quote_plus(query)}&PageNumber={page}"
