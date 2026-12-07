"""Contrato común de los scrapers y utilidades de normalización."""

import hashlib
import json
import re
import unicodedata
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime

from bs4 import BeautifulSoup

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0 Safari/537.36 JobHunterAI/0.1 (uso personal)"
)


@dataclass
class JobPosting:
    source: str
    url: str
    title: str
    company: str = "Confidencial"
    location: str | None = None
    modality: str | None = None
    salary_text: str | None = None
    description: str | None = None
    external_id: str | None = None
    posted_at: datetime | None = None
    extra: dict = field(default_factory=dict)

    @property
    def fingerprint(self) -> str:
        """Identifica la misma vacante publicada en varios portales."""
        key = "|".join(normalize(x) for x in (self.title, self.company, self.location or ""))
        return hashlib.sha256(key.encode()).hexdigest()


class Scraper(ABC):
    name: str = "base"

    @abstractmethod
    async def search(self, queries: list[str], max_pages: int) -> list[JobPosting]:
        ...


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", text).strip().lower()


_MONEY = re.compile(r"\$?\s?(\d{1,3}(?:[.,]\d{3})+|\d{6,})")


def parse_salary(text: str | None) -> tuple[float | None, float | None]:
    """'$ 2.000.000 a $ 2.500.000' -> (2000000, 2500000). Ignora valores fuera de rango razonable."""
    if not text:
        return None, None
    values = []
    for m in _MONEY.findall(text):
        v = float(re.sub(r"[.,]", "", m))
        if 300_000 <= v <= 60_000_000:
            values.append(v)
    if not values:
        return None, None
    return min(values), max(values)


def detect_modality(text: str | None) -> str | None:
    t = normalize(text or "")
    if any(k in t for k in ("remoto", "remote", "teletrabajo", "home office")):
        return "Remoto"
    if any(k in t for k in ("hibrido", "hybrid")):
        return "Híbrido"
    if any(k in t for k in ("presencial", "on-site", "onsite")):
        return "Presencial"
    return None


def extract_jsonld_jobposting(html: str) -> dict | None:
    """La mayoría de portales incluyen schema.org/JobPosting en la página de detalle.
    Es más estable que depender de clases CSS."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        candidates = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for item in candidates:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    return None


def jobposting_from_jsonld(source: str, url: str, data: dict) -> JobPosting:
    org = data.get("hiringOrganization") or {}
    loc = data.get("jobLocation") or {}
    if isinstance(loc, list):
        loc = loc[0] if loc else {}
    addr = (loc.get("address") or {}) if isinstance(loc, dict) else {}
    location = ", ".join(
        x for x in (addr.get("addressLocality"), addr.get("addressRegion"), addr.get("addressCountry")) if isinstance(x, str) and x
    ) or None
    salary_text = None
    base = data.get("baseSalary")
    if isinstance(base, dict):
        val = base.get("value") or {}
        if isinstance(val, dict):
            lo, hi = val.get("minValue") or val.get("value"), val.get("maxValue")
            salary_text = f"${lo:,.0f}".replace(",", ".") if isinstance(lo, int | float) else None
            if salary_text and isinstance(hi, int | float) and hi != lo:
                salary_text += f" - ${hi:,.0f}".replace(",", ".")
    description = BeautifulSoup(data.get("description") or "", "html.parser").get_text(" ", strip=True)
    posted = None
    if data.get("datePosted"):
        try:
            posted = datetime.fromisoformat(str(data["datePosted"]).replace("Z", "+00:00"))
        except ValueError:
            posted = None
    modality = "Remoto" if data.get("jobLocationType") == "TELECOMMUTE" else detect_modality(description)
    return JobPosting(
        source=source,
        url=url,
        title=(data.get("title") or "").strip(),
        company=(org.get("name") if isinstance(org, dict) else None) or "Confidencial",
        location=location,
        modality=modality,
        salary_text=salary_text,
        description=description[:20000],
        posted_at=posted,
    )
