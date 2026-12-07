import time
import uuid
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import api, health, telegram
from app.core.config import get_settings
from app.core.logging import get_logger, setup_logging
from app.db.session import init_db

settings = get_settings()
setup_logging(settings.log_level, json_logs=settings.env == "production")
log = get_logger("app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    from app.scheduler import build_scheduler
    from app.telegram.bot import start_bot, stop_bot

    await init_db()
    await start_bot()
    scheduler = build_scheduler() if settings.enable_scheduler else None
    if scheduler:
        scheduler.start()
    log.info("startup", env=settings.env, ai=settings.ai_enabled, telegram=settings.telegram_enabled)
    yield
    if scheduler:
        scheduler.shutdown(wait=False)
    await stop_bot()


app = FastAPI(title="JobHunter AI", version="0.1.0", lifespan=lifespan,
              docs_url=None if settings.env == "production" else "/docs")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    structlog.contextvars.bind_contextvars(request_id=request_id)
    start = time.perf_counter()
    try:
        response = await call_next(request)
    finally:
        structlog.contextvars.clear_contextvars()
    response.headers["x-request-id"] = request_id
    if request.url.path not in ("/health",):
        log.info("request", method=request.method, path=request.url.path, status=response.status_code,
                 ms=round((time.perf_counter() - start) * 1000), request_id=request_id)
    return response


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("unhandled_error", path=request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Error interno. Revisa los logs."})


app.include_router(health)
app.include_router(api)
app.include_router(telegram)
