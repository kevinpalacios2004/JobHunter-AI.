"""Configuración central. Todo sale de variables de entorno (ver .env.example)."""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    env: str = "development"
    log_level: str = "INFO"

    # Base de datos (Neon u otro PostgreSQL). Acepta postgres://, postgresql:// o postgresql+asyncpg://
    database_url: str = "sqlite+aiosqlite:///./jobhunter.db"
    db_ssl: bool = True  # Neon exige TLS; ponlo en false para el Postgres local de docker-compose

    # Seguridad de la API REST (el dashboard la usa del lado del servidor)
    api_key: str = Field(default="", description="Clave para el header X-API-Key")
    cors_origins: list[str] = ["http://localhost:3000"]

    # IA: "auto" usa Gemini si hay GEMINI_API_KEY, si no Claude
    llm_provider: str = "auto"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"  # rápido y en el plan gratis (verificado dic-2026)
    gemini_min_interval_seconds: float = 5.0  # ~12 por minuto, dentro del plan gratis
    gemini_retry_after_seconds: float = 30.0
    anthropic_api_key: str = ""
    claude_model: str = "claude-opus-5-5"
    claude_effort: str = "medium"
    # Solo se llama a Claude si el puntaje heurístico supera este umbral (control de costos)
    ai_prefilter_min_score: int = 35

    # Telegram
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""  # Único chat autorizado (el tuyo)
    telegram_webhook_url: str = ""  # Vacío = modo polling (desarrollo)
    telegram_webhook_secret: str = ""
    notify_min_score: int = 60

    # Gmail (IMAP con contraseña de aplicación) para alertas de LinkedIn/Indeed/Glassdoor y seguimiento
    gmail_user: str = ""
    gmail_app_password: str = ""

    # Planificador
    enable_scheduler: bool = True
    search_interval_hours: int = 2
    email_check_minutes: int = 30
    timezone: str = "America/Bogota"

    # Scrapers
    # "torre" quedó fuera: su API pública cambió (dic-2026) y ahora responde 400 sin sesión
    enabled_sources: list[str] = ["computrabajo", "elempleo", "gmail_alerts"]
    scraper_max_pages: int = 2
    scraper_delay_seconds: float = 3.0
    search_queries: list[str] = [
        "practicante ingenieria electronica",
        "aprendiz ingenieria electronica",
        "ingeniero electronico junior",
        "sistemas embebidos",
        "automatizacion industrial",
        "energias renovables",
    ]

    # Postulación asistida con Playwright. Desactivada por defecto.
    auto_apply_enabled: bool = False
    playwright_storage_dir: str = "./.playwright"
    documents_dir: str = "./generated"

    @field_validator("database_url")
    @classmethod
    def _normalize_db_url(cls, v: str) -> str:
        if v.startswith("postgres://"):
            v = "postgresql://" + v[len("postgres://") :]
        if v.startswith("postgresql://"):
            v = "postgresql+asyncpg://" + v[len("postgresql://") :]
        return v

    @property
    def ai_enabled(self) -> bool:
        return bool(self.gemini_api_key or self.anthropic_api_key)

    @property
    def telegram_enabled(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)


@lru_cache
def get_settings() -> Settings:
    return Settings()
