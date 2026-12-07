from app.db.models import Job, JobStatus
from app.db.session import SessionLocal
from app.scrapers.base import JobPosting
from app.services import pipeline


class FakeScraper:
    name = "fake"

    def __init__(self, postings):
        self.postings = postings


async def test_cycle_saves_per_source_and_analyzes_pending(monkeypatch):
    postings = [
        JobPosting(source="fake", url=f"https://example.com/oferta-{i}", title=f"Practicante electrónica {i}",
                   company="Empresa X", location="Medellín", description="Electrónica, redes, Python")
        for i in range(2)
    ]

    async def fake_run_source(scraper, queries, max_pages):
        return scraper.postings

    async def fake_notify(job):
        return True

    monkeypatch.setattr(pipeline, "get_scrapers", lambda _: [FakeScraper(postings)])
    monkeypatch.setattr(pipeline, "run_source", fake_run_source)
    monkeypatch.setattr("app.telegram.bot.notify_job", fake_notify)

    summary = await pipeline.run_search_cycle()
    assert summary["new"] == 2 and summary["analyzed"] == 2

    async with SessionLocal() as session:
        jobs = (await session.scalars(pipeline.select(Job).where(Job.source == "fake"))).all()
        assert all(j.analysis is not None and j.status != JobStatus.NEW for j in jobs)

    again = await pipeline.run_search_cycle()
    assert again["new"] == 0 and again["analyzed"] == 0
