from app.services import assistant, llm


async def test_answer_uses_context_and_history(monkeypatch):
    seen = {}

    async def fake_structured(system, user, schema):
        seen["user"] = user
        return schema(reply="¡Claro! Tienes buenas opciones.")

    monkeypatch.setattr(llm, "active_provider", lambda: "gemini")
    monkeypatch.setattr(llm, "structured", fake_structured)
    assistant._history.clear()

    assert await assistant.answer("¿Cómo voy?") == "¡Claro! Tienes buenas opciones."
    assert "Estadísticas" in seen["user"] and "¿Cómo voy?" in seen["user"]
    await assistant.answer("¿Y ahora?")
    assert "Kevin: ¿Cómo voy?" in seen["user"]


async def test_answer_without_ai(monkeypatch):
    monkeypatch.setattr(llm, "active_provider", lambda: None)
    assert "/buscar" in await assistant.answer("hola")



async def test_preferences_queries_and_score():
    from app.db.session import SessionLocal
    from app.services import preferences

    async with SessionLocal() as s:
        base = await preferences.search_queries(s)
        assert await preferences.add_query(s, "Ingeniero IoT")
        assert not await preferences.add_query(s, "ingeniero  iot")
        await s.commit()
        assert "ingeniero iot" in await preferences.search_queries(s)
        removed = await preferences.remove_query(s, base[0])
        await s.commit()
        assert removed == base[0] and base[0] not in await preferences.search_queries(s)
        assert await preferences.set_notify_min_score(s, 150) == 100
        await s.commit()
        assert await preferences.notify_min_score(s) == 100
        await preferences.set_notify_min_score(s, 60)
        await s.commit()


async def test_handle_message_ignores_job_and_apply_needs_button(monkeypatch):
    from unittest.mock import AsyncMock, MagicMock

    from app.db.models import Job, JobStatus
    from app.db.session import SessionLocal
    from app.services import assistant
    from app.telegram import bot

    async with SessionLocal() as s:
        job = Job(source="t", url="https://example.com/voz-1", fingerprint="voz-1", title="Técnico IoT",
                  company="ACME", status=JobStatus.NOTIFIED)
        s.add(job)
        await s.commit()
        job_id = job.id

    message = MagicMock()
    message.reply_text = AsyncMock()
    message.chat.send_action = AsyncMock()
    update = MagicMock(message=message)

    async def fake_interpret(text):
        action = "apply_job" if "postular" in text else "ignore_job"
        return assistant.BotAction(action=action, job_id=job_id, reply="ok")

    monkeypatch.setattr(assistant, "interpret", fake_interpret)

    await bot.handle_message(update, None, "quiero postularme a esa")
    kwargs = message.reply_text.await_args_list[0].kwargs
    assert kwargs["reply_markup"].inline_keyboard[0][0].callback_data == f"apply:{job_id}"
    async with SessionLocal() as s:
        assert (await s.get(Job, job_id)).status == JobStatus.NOTIFIED  # no se postuló solo

    await bot.handle_message(update, None, "ignora esa vacante")
    async with SessionLocal() as s:
        assert (await s.get(Job, job_id)).status == JobStatus.IGNORED


async def test_late_button_tap_still_processed(monkeypatch):
    from unittest.mock import AsyncMock, MagicMock

    from telegram.error import BadRequest

    from app.db.models import Job, JobStatus
    from app.db.session import SessionLocal
    from app.telegram import bot

    async with SessionLocal() as s:
        job = Job(source="t", url="https://example.com/tarde", fingerprint="tarde", title="X", company="Y",
                  status=JobStatus.NOTIFIED)
        s.add(job)
        await s.commit()
        job_id = job.id

    query = MagicMock(data=f"ignore:{job_id}")
    query.answer = AsyncMock(side_effect=BadRequest("Query is too old"))
    query.edit_message_reply_markup = AsyncMock(side_effect=BadRequest("Message is not modified"))
    query.message.reply_text = AsyncMock()
    update = MagicMock(callback_query=query)
    update.effective_chat.id = 1
    monkeypatch.setattr(bot, "is_authorized_chat", lambda _: True)

    await bot.on_button(update, None)
    async with SessionLocal() as s:
        assert (await s.get(Job, job_id)).status == JobStatus.IGNORED
