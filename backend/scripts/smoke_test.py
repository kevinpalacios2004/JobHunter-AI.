"""Prueba de humo end-to-end contra la base configurada en DATABASE_URL (usada en CI con PostgreSQL)."""

import asyncio

import httpx

from app.db.session import SessionLocal, init_db
from app.main import app
from app.scrapers.base import JobPosting
from app.services.market import build_weekly_report
from app.services.pipeline import analyze_job, save_new_jobs


async def main() -> None:
    await init_db()
    async with SessionLocal() as s:
        jobs = await save_new_jobs(s, [JobPosting("computrabajo", "https://smoke/1", "Practicante Ingeniería Electrónica",
                                                  "EPM", "Medellín", salary_text="$2.000.000", description="ESP32 PWM")])
        await s.commit()
        for j in jobs:
            await analyze_job(s, j)
        await s.commit()
    headers = {"X-API-Key": "ci"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        assert (await c.get("/health/ready")).status_code == 200
        r = await c.post(f"/api/v1/jobs/{jobs[0].id}/apply", headers=headers)
        assert r.status_code == 200, r.text
        stats = (await c.get("/api/v1/dashboard/stats", headers=headers)).json()
        assert stats["total_jobs"] == 1 and stats["avg_score"] > 0, stats
    assert "EPM" in await build_weekly_report()
    print("smoke test OK")


if __name__ == "__main__":
    asyncio.run(main())
