from app.scrapers.base import JobPosting
from app.services.ats import detect_track, heuristic_analysis, heuristic_score, is_target_company


def test_relevant_job_scores_high():
    job = JobPosting("computrabajo", "u", "Practicante Ingeniería Electrónica", "ISAGEN", "Medellín",
                     description="Sistemas embebidos con ESP32, PWM, electrónica de potencia y energía solar")
    assert heuristic_score(job) >= 80


def test_unrelated_senior_job_scores_low():
    job = JobPosting("computrabajo", "u", "Gerente Senior de Ventas", "Tienda X", "Bogotá", description="ventas retail")
    assert heuristic_score(job) < 20


def test_target_company_and_track():
    assert is_target_company("Schneider Electric")
    assert not is_target_company("Panadería La 80")
    assert detect_track("Técnico PLC SCADA automatización industrial") == "automatizacion"
    assert detect_track("Ingeniero solar fotovoltaica") == "renovables"


def test_heuristic_analysis_shape():
    job = JobPosting("x", "u", "Ingeniero firmware junior", "ABB", "Remoto", description="firmware stm32 rtos esp32")
    a = heuristic_analysis(job, 70)
    assert a.track == "embedded" and "stm32" in a.missing_keywords


def test_llm_provider_selection(monkeypatch):
    from app.core.config import get_settings
    from app.services import llm

    s = get_settings()
    monkeypatch.setattr(s, "gemini_api_key", "g")
    monkeypatch.setattr(s, "anthropic_api_key", "a")
    assert llm.active_provider() == "gemini"
    monkeypatch.setattr(s, "llm_provider", "claude")
    assert llm.active_provider() == "claude"
    monkeypatch.setattr(s, "llm_provider", "auto")
    monkeypatch.setattr(s, "gemini_api_key", "")
    assert llm.active_provider() == "claude"
    monkeypatch.setattr(s, "anthropic_api_key", "")
    assert llm.active_provider() is None and llm.engine_label() == "heuristico"
