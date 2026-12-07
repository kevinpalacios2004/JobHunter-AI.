from app.scrapers.base import Scraper
from app.scrapers.computrabajo import ComputrabajoScraper
from app.scrapers.elempleo import ElempleoScraper
from app.scrapers.gmail_alerts import GmailAlertsScraper
from app.scrapers.torre import TorreScraper

SCRAPERS: dict[str, type[Scraper]] = {
    s.name: s for s in (TorreScraper, ComputrabajoScraper, ElempleoScraper, GmailAlertsScraper)
}


def get_scrapers(enabled: list[str]) -> list[Scraper]:
    return [SCRAPERS[name]() for name in enabled if name in SCRAPERS]
