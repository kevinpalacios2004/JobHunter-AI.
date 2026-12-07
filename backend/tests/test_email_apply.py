from types import SimpleNamespace

from app.db.models import StoredFile
from app.db.session import SessionLocal
from app.services import email_apply


def _job(description: str):
    return SimpleNamespace(description=description)


def test_contact_email_skips_portal_and_noreply():
    job = _job("Envía tu HV a noreply@computrabajo.com o a Talento.Humano@Empresa.com.co. Logo: img@2x.png")
    assert email_apply.contact_email(job) == "talento.humano@empresa.com.co"
    assert email_apply.contact_email(_job("Postúlate en el portal")) is None


async def test_send_application_email_attaches_base_cv(monkeypatch):
    sent = {}

    class FakeSMTP:
        def __init__(self, *a, **k): ...
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def login(self, user, pwd): sent["login"] = user
        def send_message(self, msg): sent["msg"] = msg

    monkeypatch.setattr(email_apply.smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setattr(email_apply, "get_settings",
                        lambda: SimpleNamespace(gmail_user="yo@gmail.com", gmail_app_password="x"))

    async with SessionLocal() as session:
        await email_apply.save_base_cv(session, "Kevin.pdf", b"%PDF-1.4 prueba")
        await session.commit()
        cv = await session.get(StoredFile, email_apply.CV_KEY)
        await email_apply.send_application_email("rrhh@empresa.com", "Postulación", "Hola", cv, None)

    msg = sent["msg"]
    assert msg["To"] == "rrhh@empresa.com" and sent["login"] == "yo@gmail.com"
    files = [p.get_filename() for p in msg.iter_attachments()]
    assert files == ["Kevin.pdf"]
