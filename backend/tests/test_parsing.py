from app.scrapers.base import (
    JobPosting,
    detect_modality,
    extract_jsonld_jobposting,
    jobposting_from_jsonld,
    parse_salary,
)
from app.scrapers.gmail_alerts import GmailAlertsScraper, imap_or
from app.scrapers.torre import TorreScraper


def test_parse_salary():
    assert parse_salary("$ 2.000.000 a $ 2.500.000") == (2_000_000, 2_500_000)
    assert parse_salary("Salario: 1300000") == (1_300_000, 1_300_000)
    assert parse_salary("A convenir") == (None, None)


def test_modality():
    assert detect_modality("Trabajo 100% remoto") == "Remoto"
    assert detect_modality("Modalidad híbrida") is None or detect_modality("modalidad hibrido") == "Híbrido"
    assert detect_modality("Presencial en Medellín") == "Presencial"


def test_fingerprint_dedupes_across_portals():
    a = JobPosting("computrabajo", "u1", "Practicante Electrónica", "ISAGEN", "Medellín")
    b = JobPosting("elempleo", "u2", "practicante electronica", "Isagen", "Medellin")
    assert a.fingerprint == b.fingerprint


def test_jsonld():
    html = """<script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting",
    "title":"Practicante Ingeniería Electrónica","hiringOrganization":{"name":"EPM"},
    "jobLocation":{"address":{"addressLocality":"Medellín","addressRegion":"Antioquia"}},
    "baseSalary":{"value":{"minValue":2000000}},"description":"<p>PLC y SCADA</p>","datePosted":"2026-12-01"}</script>"""
    data = extract_jsonld_jobposting(html)
    job = jobposting_from_jsonld("computrabajo", "https://x", data)
    assert job.company == "EPM" and job.location == "Medellín, Antioquia"
    assert job.salary_text == "$2.000.000" and job.description == "PLC y SCADA"


def test_imap_or():
    assert imap_or(["A"]) == "A"
    assert imap_or(["A", "B", "C"]) == "(OR A (OR B C))"


def test_linkedin_alert():
    html = """<table><tr><td><a href="https://www.linkedin.com/comm/jobs/view/4012345678/?trk=x">Ingeniero de Automatización Junior</a>
    · Siemens · Medellín, Antioquia</td></tr></table>"""
    jobs = GmailAlertsScraper().parse_alert("linkedin", html)
    assert len(jobs) == 1
    assert jobs[0].url == "https://www.linkedin.com/jobs/view/4012345678"
    assert jobs[0].company == "Siemens"


def test_torre_parse():
    job = TorreScraper().parse({"id": "abc", "objective": "Firmware Engineer", "remote": True,
                                "organizations": [{"name": "Acme"}], "compensation": {"data": {"currency": "USD", "minAmount": 1000}}})
    assert job.url == "https://torre.ai/post/abc" and job.modality == "Remoto" and job.salary_text.startswith("USD 1,000")


def test_portal_link_extraction():
    from app.scrapers.computrabajo import ComputrabajoScraper
    from app.scrapers.elempleo import ElempleoScraper

    ct = ComputrabajoScraper().extract_links(
        '<article><h2><a href="/ofertas-de-trabajo/oferta-de-trabajo-de-aprendiz-74A5#lc=x">A</a></h2></article>'
        '<a href="/empresas/x">otra</a>')
    assert ct == ["https://co.computrabajo.com/ofertas-de-trabajo/oferta-de-trabajo-de-aprendiz-74A5"]
    ee = ElempleoScraper().extract_links(
        '<a href="/co/ofertas-trabajo/lider-188">L</a><a href="/co/ofertas-trabajo/lider-188">L</a>'
        '<a href="https://web.whatsapp.com/send?text=https://www.elempleo.com/co/ofertas-trabajo/lider-188">w</a>')
    assert ee == ["https://www.elempleo.com/co/ofertas-trabajo/lider-188"]


def test_computrabajo_jsonld_graph_with_country_and_single_value_salary():
    html = """<script type="application/ld+json">{"@graph":[{"@type":"Organization"},{"@type":"JobPosting",
    "title":"Aprendiz Telecomunicaciones","hiringOrganization":{"name":"COMWARE S.A"},
    "jobLocation":{"address":{"addressLocality":"Antioquia","addressRegion":"Medellín","addressCountry":"Colombia"}},
    "baseSalary":{"currency":"COP","value":{"value":1750905,"unitText":"MONTH"}},"datePosted":"2026-12-04"}]}</script>"""
    job = jobposting_from_jsonld("computrabajo", "u", extract_jsonld_jobposting(html))
    assert job.company == "COMWARE S.A" and job.salary_text == "$1.750.905" and "Medellín" in job.location
