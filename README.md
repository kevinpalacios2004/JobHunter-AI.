# JobHunter AI

Agente que busca vacantes de ingeniería electrónica cada 2 horas, mide la compatibilidad con tu CV usando
IA (Gemini gratis o Claude), te avisa por Telegram con los botones **POSTULARME**, **VER CV** e **IGNORAR**, prepara tus
documentos y lleva el registro de tus postulaciones en un dashboard.

> **Nunca postula sin tu autorización.** POSTULARME solo prepara documentos; el envío pide una segunda
> confirmación. Detalles en [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Qué incluye este MVP

| Módulo | Estado |
|---|---|
| 1. Buscador: Computrabajo y Elempleo (HTML + JSON-LD), LinkedIn/Indeed/Glassdoor vía alertas de Gmail | ✅ |
| 2. Análisis ATS: puntaje, requisitos, fortalezas, debilidades, palabras faltantes, recomendaciones | ✅ |
| 3. CV ATS (PDF y DOCX), carta, correo, mensaje de LinkedIn, preparación de entrevista; 4 enfoques | ✅ |
| 4. Bot de Telegram con botones | ✅ |
| 5. Postulación con doble confirmación + Playwright asistido (apagado por defecto) | ✅ |
| 6. Dashboard Next.js con KPIs y gráficas | ✅ |
| 7. Seguimiento de correos (entrevistas, pruebas, rechazos, reclutadores) | ✅ |
| 8. Informe semanal de mercado (lunes 7:00 a. m.) | ✅ |
| 9. Aprendizaje de tus POSTULARME/IGNORAR | ✅ |
| Torre (su API pública cambió), Magneto, Glassdoor directo, Pinecone, Clerk, Azure | Fase 2 (ver arquitectura) |

## Estructura

```
backend/            FastAPI + Playwright + Claude + Telegram
  app/api/          Rutas REST y esquemas
  app/scrapers/     Torre, Computrabajo, Elempleo, alertas de Gmail
  app/services/     ATS, documentos, pipeline, aprendizaje, mercado, seguimiento, KPIs
  app/telegram/     Bot
  app/automation/   Postulación asistida y login de portales
  app/data/profile.json   ← TU CV BASE (edítalo)
  sql/schema.sql    Esquema PostgreSQL
  tests/            Pruebas (pytest)
frontend/           Next.js 16 + TypeScript + Tailwind 4 + componentes estilo shadcn/ui
docs/ARCHITECTURE.md
render.yaml         Blueprint de despliegue
.github/workflows/  CI
```

## Puesta en marcha local

1. **Completa tu perfil** en `backend/app/data/profile.json` (correo, teléfono, LinkedIn, universidad).
2. Copia `.env.example` a `.env` y llena las claves (cómo conseguir cada una está comentado en el archivo).
3. Backend:
   ```bash
   cd backend
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements-dev.txt
   playwright install chromium
   uvicorn app.main:app --reload          # http://localhost:8000/docs
   ```
4. Dashboard:
   ```bash
   cd frontend && npm install
   API_URL=http://localhost:8000 API_KEY=<tu API_KEY> npm run dev   # http://localhost:3000
   ```
5. En Telegram escribe `/start` a tu bot. Si aún no pusiste `TELEGRAM_CHAT_ID`, el bot te dice cuál es.
   Comandos: `/buscar`, `/resumen`, `/informe`.

Con Docker: `docker compose up --build` (levanta Postgres, API y dashboard).

Pruebas: `cd backend && pytest` (16 pruebas) y `python -m scripts.smoke_test` contra PostgreSQL.

## Despliegue (Render + Neon)

1. Crea una base en Neon y copia la *connection string*.
2. En Render: **New > Blueprint** y elige este repositorio. Completa las variables marcadas como `sync: false`.
3. Pon `TELEGRAM_WEBHOOK_URL=https://jobhunter-api.onrender.com/telegram/webhook` y `API_URL` del dashboard
   con la URL de la API.
4. La API usa el plan **Starter**: el plan gratuito se duerme y no correría la búsqueda cada 2 horas.
   Si Playwright se queda sin memoria (512 MB), sube a Standard o desactiva Computrabajo/Elempleo en `ENABLED_SOURCES`.

## Postulación automática (opcional)

1. En tu computador: `cd backend && python -m app.automation.login computrabajo` e inicia sesión.
2. Copia `backend/.playwright/computrabajo.json` al servidor (es tu sesión: trátala como contraseña).
3. Activa `AUTO_APPLY_ENABLED=true`. En Telegram aparecerá **ENVIAR AUTOMÁTICO** después de POSTULARME.

## Avisos importantes

- Los selectores de Computrabajo y Elempleo dependen de su HTML actual; si un portal lo cambia, ajusta
  `LINK_SELECTOR` en su scraper. El detalle se lee del JSON-LD `JobPosting`, que es más estable.
- Respeta los términos de cada portal: búsquedas espaciadas (`SCRAPER_DELAY_SECONDS`), sin imágenes, uso personal.
- Costos de Claude: solo se analizan con IA las vacantes que pasan el filtro heurístico (`AI_PREFILTER_MIN_SCORE`),
  y los documentos se generan una sola vez por vacante.
