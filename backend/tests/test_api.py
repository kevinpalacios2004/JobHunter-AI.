import httpx
import pytest

from app.db.session import SessionLocal
from app.main import app
from app.scrapers.base import JobPosting
from app.services.pipeline import analyze_job, save_new_jobs

H = {"X-API-Key": "test-key"}


@pytest.fixture
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c


async def _seed():
    async with SessionLocal() as s:
        jobs = await save_new_jobs(s, [
            JobPosting("computrabajo", "https://a/1", "Practicante Electrónica", "ISAGEN", "Medellín",
                       salary_text="$2.000.000", description="ESP32 PWM sistemas embebidos"),
            JobPosting("elempleo", "https://b/1", "practicante electronica", "Isagen", "Medellin"),  # duplicado
        ])
        await s.commit()
        for j in jobs:
            await analyze_job(s, j)
        await s.commit()
        return jobs


async def test_auth_required(client):
    assert (await client.get("/api/v1/jobs")).status_code == 401
    assert (await client.get("/health")).status_code == 200


async def test_pipeline_and_endpoints(client):
    jobs = await _seed()
    assert len(jobs) == 1  # deduplicado entre portales
    r = await client.get("/api/v1/jobs", headers=H)
    assert r.status_code == 200
    data = r.json()
    assert any(i["company"] == "ISAGEN" and i["analysis"]["engine"] == "heuristico" for i in data["items"])

    job_id = jobs[0].id
    r = await client.post(f"/api/v1/jobs/{job_id}/apply", headers=H)
    assert r.status_code == 200, r.text
    app_id = r.json()["id"]
    assert r.json()["status"] == "documentos_listos"

    r = await client.get(f"/api/v1/jobs/{job_id}/documents/cv_pdf", headers=H)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")

    r = await client.patch(f"/api/v1/applications/{app_id}", headers=H, json={"status": "entrevista"})
    assert r.json()["status"] == "entrevista"

    st = (await client.get("/api/v1/dashboard/stats", headers=H)).json()
    assert st["total_jobs"] >= 1 and st["interviews"] >= 1 and st["avg_score"] > 0


async def test_telegram_webhook_rejects_without_secret(client):
    assert (await client.post("/telegram/webhook", json={})).status_code == 403
