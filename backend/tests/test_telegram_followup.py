from datetime import UTC, datetime

from app.db.models import Job, JobAnalysis
from app.services.followup import classify
from app.services.mailbox import MailMessage
from app.telegram.bot import format_job, job_keyboard


def test_format_job_and_buttons():
    job = Job(id=7, source="computrabajo", url="https://x/1?a=1&b=2", title="Practicante <Electrónica>", company="ISAGEN",
              location="Medellín", modality="Presencial", salary_text="$2.000.000", is_target_company=True,
              heuristic_score=70, found_at=datetime.now(UTC))
    job.analysis = JobAnalysis(score=91, track="embedded", strengths=["ESP32"], missing_keywords=["PLC"], skills=[])
    text = format_job(job)
    assert "Nueva Vacante Detectada" in text and "91%" in text and "&lt;Electrónica&gt;" in text
    buttons = [b.text for b in job_keyboard(7).inline_keyboard[0]]
    assert buttons == ["✅ POSTULARME", "📄 VER CV", "❌ IGNORAR"]
    assert job_keyboard(7).inline_keyboard[0][0].callback_data == "apply:7"


def _mail(sender, subject, text=""):
    return MailMessage("id", sender, subject, datetime.now(UTC), text, "")


def test_classify_emails():
    assert classify(_mail("rrhh@epm.com.co", "Citación a entrevista - Practicante"))[0] == "entrevista"
    assert classify(_mail("talento@siemens.com", "Prueba técnica", "Completa la prueba técnica en HackerRank"))[0] == "prueba"
    assert classify(_mail("jobalerts-noreply@linkedin.com", "Nuevas vacantes: entrevista")) is None
    assert classify(_mail("amigo@gmail.com", "Hola")) is None
