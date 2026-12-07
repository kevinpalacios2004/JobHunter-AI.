"""Torre.ai expone una API pública de búsqueda de oportunidades; no hace falta navegador."""

import httpx

from app.core.logging import get_logger
from app.scrapers.base import USER_AGENT, JobPosting, Scraper, detect_modality

log = get_logger(__name__)
SEARCH_URL = "https://search.torre.co/opportunities/_search/"


class TorreScraper(Scraper):
    name = "torre"

    def build_payload(self, query: str) -> dict:
        return {"and": [{"skill/role": {"text": query, "experience": "potential-to-develop"}}, {"remote": True}]}

    async def search(self, queries: list[str], max_pages: int) -> list[JobPosting]:
        jobs: dict[str, JobPosting] = {}
        async with httpx.AsyncClient(timeout=30, headers={"User-Agent": USER_AGENT}) as client:
            for q in queries:
                for page in range(max_pages):
                    resp = await client.post(SEARCH_URL, params={"size": 20, "offset": page * 20, "lang": "es"},
                                             json=self.build_payload(q))
                    resp.raise_for_status()
                    batch = resp.json().get("results", [])
                    for item in batch:
                        job = self.parse(item)
                        if job:
                            jobs[job.url] = job
                    if len(batch) < 20:
                        break
        return list(jobs.values())

    def parse(self, item: dict) -> JobPosting | None:
        oid = item.get("id")
        if not oid:
            return None
        orgs = item.get("organizations") or []
        comp = item.get("compensation") or {}
        data = comp.get("data") or {}
        salary = None
        if data.get("minAmount"):
            salary = f"{data.get('currency', '')} {data['minAmount']:,}".strip()
            if data.get("maxAmount"):
                salary += f" - {data['maxAmount']:,}"
            if data.get("periodicity"):
                salary += f" / {data['periodicity']}"
        locations = item.get("locations") or []
        location = ", ".join(locations) if locations else ("Remoto" if item.get("remote") else None)
        return JobPosting(
            source=self.name,
            url=f"https://torre.ai/post/{oid}",
            external_id=str(oid),
            title=item.get("objective") or "",
            company=orgs[0].get("name") if orgs else "Confidencial",
            location=location,
            modality="Remoto" if item.get("remote") else detect_modality(item.get("type")),
            salary_text=salary,
            description=" ".join(s.get("name", "") for s in item.get("skills") or []),
        )
