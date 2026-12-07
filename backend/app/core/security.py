"""Autenticación de la API por clave (X-API-Key) con comparación en tiempo constante."""

import hmac

from fastapi import Header, HTTPException, status

from app.core.config import get_settings


async def require_api_key(x_api_key: str = Header(default="")) -> None:
    expected = get_settings().api_key
    if not expected:
        # Sin clave configurada solo se permite en desarrollo
        if get_settings().env == "production":
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "API_KEY no configurada")
        return
    if not hmac.compare_digest(x_api_key.encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "API key inválida")


def is_authorized_chat(chat_id: int | str | None) -> bool:
    allowed = get_settings().telegram_chat_id
    return bool(allowed) and str(chat_id) == str(allowed)
