"""Preferencias editables desde Telegram, guardadas en la base de datos.

Se combinan con los valores de config.py: las búsquedas base siguen ahí y aquí
se guardan las que agregas o quitas, y el puntaje mínimo para avisarte."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import UserSetting


async def _get(session: AsyncSession, key: str, default):
    row = await session.get(UserSetting, key)
    return row.value.get("v", default) if row else default


async def _set(session: AsyncSession, key: str, value) -> None:
    row = await session.get(UserSetting, key)
    if row:
        row.value = {"v": value}
    else:
        session.add(UserSetting(key=key, value={"v": value}))


def _norm(q: str) -> str:
    return " ".join(q.lower().split())


async def search_queries(session: AsyncSession) -> list[str]:
    removed = set(await _get(session, "removed_queries", []))
    queries = [q for q in get_settings().search_queries if _norm(q) not in removed]
    for q in await _get(session, "extra_queries", []):
        if q not in queries and q not in removed:
            queries.append(q)
    return queries


async def add_query(session: AsyncSession, query: str) -> bool:
    q = _norm(query)
    if not q or q in [_norm(x) for x in await search_queries(session)]:
        return False
    extra = await _get(session, "extra_queries", [])
    removed = [r for r in await _get(session, "removed_queries", []) if r != q]
    await _set(session, "extra_queries", [*extra, q])
    await _set(session, "removed_queries", removed)
    return True


async def remove_query(session: AsyncSession, query: str) -> str | None:
    """Quita la búsqueda que mejor coincide; devuelve cuál quitó."""
    q = _norm(query)
    current = await search_queries(session)
    match = next((x for x in current if _norm(x) == q), None) or next(
        (x for x in current if q in _norm(x) or _norm(x) in q), None)
    if not match:
        return None
    m = _norm(match)
    await _set(session, "extra_queries", [x for x in await _get(session, "extra_queries", []) if x != m])
    await _set(session, "removed_queries", [*await _get(session, "removed_queries", []), m])
    return match


async def notify_min_score(session: AsyncSession) -> int:
    return int(await _get(session, "notify_min_score", get_settings().notify_min_score))


async def set_notify_min_score(session: AsyncSession, value: int) -> int:
    value = max(0, min(100, int(value)))
    await _set(session, "notify_min_score", value)
    return value
