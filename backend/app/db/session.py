from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings


def _engine_kwargs(url: str, ssl: bool) -> dict:
    if url.startswith("postgresql+asyncpg://"):
        # asyncpg no entiende ?sslmode=, así que TLS se pasa en connect_args
        return {"pool_pre_ping": True, "pool_size": 5, "max_overflow": 5,
                "connect_args": {"ssl": "require"} if ssl else {}}
    return {}


def _clean_url(url: str) -> str:
    if url.startswith("postgresql+asyncpg://") and "?" in url:
        base, _, query = url.partition("?")
        params = [p for p in query.split("&") if not p.startswith(("sslmode=", "channel_binding="))]
        return base + ("?" + "&".join(params) if params else "")
    return url


_settings = get_settings()
engine = create_async_engine(_clean_url(_settings.database_url), **_engine_kwargs(_settings.database_url, _settings.db_ssl))
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


async def init_db() -> None:
    from app.db.models import Base

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
