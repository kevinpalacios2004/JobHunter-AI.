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


def test_voice_intent():
    from app.telegram.bot import voice_intent

    assert voice_intent("Búscame vacantes nuevas") == "buscar"
    assert voice_intent("dame el resumen") == "resumen"
    assert voice_intent("mándame el informe de mercado") == "informe"
    assert voice_intent("¿qué me pueden preguntar en una entrevista de automatización industrial?") is None
