# Arquitectura de JobHunter AI (MVP)

## Vista general

```
                    ┌──────────────── cada 2 h (APScheduler) ────────────────┐
                    ▼                                                         │
┌──────────────────────────────┐   ┌──────────────┐   ┌──────────────────┐   │
│ Fuentes                      │──▶│ Pipeline     │──▶│ Motor ATS        │   │
│ • Torre (desactivado)        │   │ dedupe por   │   │ 1. heurístico    │   │
│ • Computrabajo (HTML+JSON-LD)│   │ URL + huella │   │ 2. Claude (JSON  │   │
│ • Elempleo (HTML+JSON-LD)    │   │ (cargo,      │   │    validado)     │   │
│ • Gmail: alertas de LinkedIn,│   │  empresa,    │   │ 3. + aprendizaje │   │
│   Indeed y Glassdoor (IMAP)  │   │  ciudad)     │   └────────┬─────────┘   │
└──────────────────────────────┘   └──────────────┘            │             │
                                                               ▼             │
┌───────────────┐  webhook  ┌──────────────────────────┐  ┌──────────────┐   │
│ Telegram (tú) │◀─────────▶│ FastAPI                  │◀▶│ PostgreSQL   │   │
│ POSTULARME    │           │ /api/v1 (X-API-Key)      │  │ (Neon)       │   │
│ VER CV        │           │ /telegram/webhook        │  └──────────────┘   │
│ IGNORAR       │           │ documentos DOCX/PDF      │                     │
└───────────────┘           │ Playwright (postulación) │─────────────────────┘
                            └────────────▲─────────────┘
                                         │ server-side, API key
                            ┌────────────┴─────────────┐
                            │ Next.js dashboard        │
                            │ (Basic Auth vía proxy.ts)│
                            └──────────────────────────┘
```

El MVP es un **monolito modular**: un solo servicio FastAPI con módulos separados
(`scrapers/`, `services/`, `telegram/`, `automation/`). Cada módulo tiene una frontera clara,
así que se puede extraer a un microservicio cuando el volumen lo pida:

| Módulo hoy                 | Microservicio futuro          | Cuándo separarlo                          |
|----------------------------|-------------------------------|-------------------------------------------|
| `scrapers/` + scheduler    | `scraper-worker` (cola)       | Más fuentes o búsquedas en paralelo       |
| `services/ats.py`          | `ats-service`                 | Varios usuarios (SaaS) o batch de Claude  |
| `services/documents.py`    | `docs-service`                | Plantillas de CV con diseño               |
| `automation/apply.py`      | `apply-worker` aislado        | Siempre que se active el envío automático |
| `telegram/bot.py`          | `notifier`                    | Más canales (correo, WhatsApp)            |

## Módulos del requerimiento → código

| # | Módulo                     | Dónde                                                     |
|---|----------------------------|-----------------------------------------------------------|
| 1 | Buscador                   | `backend/app/scrapers/*`, `services/pipeline.py`, `scheduler.py` |
| 2 | Compatibilidad / ATS       | `services/ats.py`                                         |
| 3 | Documentos (PDF/DOCX)      | `services/documents.py`                                   |
| 4 | Telegram                   | `telegram/bot.py`                                         |
| 5 | Postulación                | `services/applications.py`, `automation/apply.py`         |
| 6 | Dashboard                  | `frontend/`, `services/stats.py`                          |
| 7 | Seguimiento de correos     | `services/followup.py`, `services/mailbox.py`             |
| 8 | Inteligencia de mercado    | `services/market.py` (lunes 7:00 a. m.)                   |
| 9 | Aprendizaje continuo       | `services/learning.py`                                    |

## Flujo de postulación (nunca sin tu autorización)

1. Llega la alerta a Telegram con POSTULARME, VER CV e IGNORAR.
2. **POSTULARME** genera CV, carta, correo, mensaje de LinkedIn y preparación de entrevista, te los envía y
   registra la postulación como `documentos_listos`. **No envía nada al portal.**
3. Segunda confirmación:
   - **YA ME POSTULÉ**: postulaste tú con el enlace; queda como `enviada`.
   - **ENVIAR AUTOMÁTICO** (solo con `AUTO_APPLY_ENABLED=true` y en Computrabajo, Elempleo o Torre):
     Playwright llena el formulario. Si hay un campo requerido que no sabe llenar, se detiene **antes** de
     enviar, marca `requiere_revision` y te manda una captura.
4. LinkedIn, Indeed y Glassdoor nunca se automatizan: sus términos lo prohíben y pueden bloquear tu cuenta.

## Base de datos

Tablas: `jobs`, `job_analyses`, `applications`, `feedback_events`, `preferences`, `email_events`,
`search_runs`. SQL en `backend/sql/schema.sql`. La app las crea al arrancar (`init_db`).
Para cambios de esquema futuros conviene agregar Alembic.

## API REST (`/api/v1`, header `X-API-Key`)

| Método | Ruta                                   | Uso                                      |
|--------|----------------------------------------|------------------------------------------|
| GET    | `/health`, `/health/ready`             | Liveness y readiness (verifica la BD)    |
| GET    | `/jobs?min_score&status&source&target_only` | Lista paginada                      |
| GET    | `/jobs/{id}`                           | Detalle + análisis ATS                   |
| POST   | `/jobs/{id}/ignore`                    | Ignorar (alimenta el aprendizaje)        |
| POST   | `/jobs/{id}/apply`                     | Preparar documentos (no envía)           |
| GET    | `/jobs/{id}/documents/{cv_pdf|cv_docx|cover_letter_docx}` | Descargar         |
| GET    | `/applications`                        | Postulaciones                            |
| PATCH  | `/applications/{id}`                   | Cambiar estado (entrevista, oferta...)   |
| GET    | `/dashboard/stats`                     | KPIs y series para gráficas              |
| GET    | `/market/report`                       | Informe de mercado                       |
| POST   | `/search/run`                          | Lanzar una búsqueda ya                   |
| GET    | `/profile`                             | Perfil base                              |
| POST   | `/telegram/webhook`                    | Solo Telegram (token secreto)            |

## Seguridad

- API protegida con `X-API-Key` (comparación en tiempo constante). El dashboard la usa solo desde el servidor.
- El bot ignora cualquier chat distinto de `TELEGRAM_CHAT_ID`; el webhook valida `X-Telegram-Bot-Api-Secret-Token`.
- Gmail se lee por IMAP en modo solo lectura (`BODY.PEEK`, `readonly=True`).
- Secretos solo en variables de entorno; contenedores con usuario sin privilegios; `/docs` desactivado en producción.
- Prompt de Claude con datos de vacante entre etiquetas y salida validada con Pydantic (la vacante no puede cambiar el formato).

## Errores, logs y monitoreo

- Cada fuente corre aislada: si una falla, se registra en `search_runs.error` y las demás siguen.
- Llamadas a Claude con manejo de rate limit, errores de API y rechazos; si fallan, se usa el análisis heurístico.
- Logs JSON estructurados (structlog) con `request_id` por petición; Render los muestra y permite exportarlos.
- `/health` para el health check de Render y `/health/ready` para verificar la base de datos.
- Siguiente paso recomendado: Sentry (errores) y Better Stack o Grafana Cloud (logs y alertas).

## Despliegue

- **Ahora**: Render (API + dashboard, `render.yaml`) + Neon (PostgreSQL). CI en GitHub Actions.
- **Escalar a Azure**: Azure Container Apps (API y workers, escalado a cero), Azure Database for PostgreSQL
  Flexible Server, Key Vault para secretos, Application Insights para monitoreo. Las mismas imágenes Docker sirven.
- Pinecone queda para la fase SaaS (búsqueda semántica de vacantes entre muchos usuarios); con un solo
  perfil, el filtro heurístico + Claude es más barato y explicable.
