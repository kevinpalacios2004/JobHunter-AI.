"""Bot de Telegram (módulo 4). Solo responde al chat configurado en TELEGRAM_CHAT_ID.

Producción: webhook (POST /telegram/webhook con token secreto).
Desarrollo: polling (si TELEGRAM_WEBHOOK_URL está vacío)."""

import asyncio
import html
from pathlib import Path

from sqlalchemy import select
from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, InputFile, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.security import is_authorized_chat
from app.db.models import Application as AppModel
from app.db.models import ApplicationStatus, Job, JobStatus
from app.db.session import SessionLocal
from app.services.applications import mark_submitted, prepare_application, submit_application
from app.services.documents import get_or_generate
from app.services.email_apply import contact_email, get_base_cv, save_base_cv, send_application_email
from app.services.learning import record_feedback

log = get_logger(__name__)
_app: Application | None = None
_background: set[asyncio.Task] = set()
_job_locks: dict[str, asyncio.Lock] = {}  # evita procesar dos toques de la misma vacante a la vez


def esc(v) -> str:
    return html.escape(str(v)) if v not in (None, "") else "No especificado"


def format_job(job: Job) -> str:
    a = job.analysis
    score = a.score if a else job.heuristic_score
    badge = "🟢" if score >= 80 else "🟡" if score >= 60 else "🟠"
    target = " ⭐ Empresa objetivo" if job.is_target_company else ""
    lines = [
        "🚨 <b>Nueva Vacante Detectada</b>" + target,
        "",
        f"🏢 <b>Empresa:</b> {esc(job.company)}",
        f"💼 <b>Cargo:</b> {esc(job.title)}",
        f"📍 <b>Ubicación:</b> {esc(job.location)}",
        f"🏠 <b>Modalidad:</b> {esc(job.modality)}",
        f"💰 <b>Salario:</b> {esc(job.salary_text)}",
        f"{badge} <b>Compatibilidad:</b> {score}%",
        f"📅 <b>Fecha:</b> {(job.posted_at or job.found_at).strftime('%Y-%m-%d')}",
        f"🌐 <b>Fuente:</b> {esc(job.source)}",
    ]
    if a and a.strengths:
        lines += ["", "✅ " + esc("; ".join(a.strengths[:2]))]
    if a and a.missing_keywords:
        lines += ["⚠️ Faltan en tu CV: " + esc(", ".join(a.missing_keywords[:6]))]
    lines += ["", f'🔗 <a href="{html.escape(job.url, quote=True)}">Ver vacante</a>']
    return "\n".join(lines)


def job_keyboard(job_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ POSTULARME", callback_data=f"apply:{job_id}"),
        InlineKeyboardButton("📄 VER CV", callback_data=f"cv:{job_id}"),
        InlineKeyboardButton("❌ IGNORAR", callback_data=f"ignore:{job_id}"),
    ]])


def submit_keyboard(job: Job) -> InlineKeyboardMarkup:
    row = [InlineKeyboardButton("🔗 Abrir vacante", url=job.url)]
    if get_settings().auto_apply_enabled:
        row.append(InlineKeyboardButton("🚀 ENVIAR AUTOMÁTICO", callback_data=f"submit:{job.id}"))
    return InlineKeyboardMarkup([row, [InlineKeyboardButton("📨 YA ME POSTULÉ", callback_data=f"sent:{job.id}")]])


async def notify_job(job: Job) -> bool:
    if not _app:
        return False
    try:
        await _app.bot.send_message(get_settings().telegram_chat_id, format_job(job), parse_mode=ParseMode.HTML,
                                    reply_markup=job_keyboard(job.id), disable_web_page_preview=True)
        return True
    except Exception:
        log.exception("telegram_notify_failed", job_id=job.id)
        return False


async def send_text(text: str) -> None:
    if _app:
        for i in range(0, len(text), 4000):  # límite de Telegram: 4096 caracteres
            await _app.bot.send_message(get_settings().telegram_chat_id, text[i:i + 4000], parse_mode=ParseMode.HTML,
                                        disable_web_page_preview=True)


async def _send_files(chat_id, files: dict[str, str], keys: list[str]) -> None:
    for key in keys:
        path = Path(files[key])
        with path.open("rb") as fh:
            await _app.bot.send_document(chat_id, InputFile(fh, filename=path.name))


def _authorized(update: Update) -> bool:
    ok = is_authorized_chat(update.effective_chat.id if update.effective_chat else None)
    if not ok:
        log.warning("telegram_unauthorized", chat_id=update.effective_chat and update.effective_chat.id)
    return ok


async def cmd_start(update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    if not is_authorized_chat(chat_id):
        await update.message.reply_text(f"Tu chat id es {chat_id}. Ponlo en TELEGRAM_CHAT_ID para activar el bot.")
        return
    await update.message.reply_text(
        "🤖 JobHunter AI activo. Pregúntame lo que quieras, por texto o nota de voz.\nEnvíame tu hoja de vida en PDF para actualizarla.\n/buscar - buscar vacantes ahora\n/resumen - estadísticas\n/informe - informe de mercado"
    )


async def cmd_search(update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
    if not _authorized(update):
        return
    from app.services.pipeline import run_search_cycle

    await update.message.reply_text("🔎 Buscando vacantes... te aviso cuando termine.")

    async def _run():
        r = await run_search_cycle()
        await send_text("Búsqueda en curso, espera el siguiente ciclo." if r.get("skipped") else
                        f"✅ Búsqueda lista: {r['found']} encontradas, {r['new']} nuevas, {r['notified']} notificadas.")

    task = asyncio.create_task(_run())
    _background.add(task)
    task.add_done_callback(_background.discard)


async def cmd_summary(update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
    if not _authorized(update):
        return
    from app.services.stats import dashboard_stats

    async with SessionLocal() as s:
        st = await dashboard_stats(s)
    await update.message.reply_text(
        f"📊 Vacantes: {st['total_jobs']} | Notificadas: {st['notified']} | Postuladas: {st['applied']}\n"
        f"Compatibilidad promedio: {st['avg_score']}% | Entrevistas: {st['interviews']} | Ofertas: {st['offers']}"
    )


async def cmd_report(update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
    if not _authorized(update):
        return
    from app.services.market import send_weekly_report

    await send_weekly_report()


async def _remove_buttons(query) -> None:
    try:
        await query.edit_message_reply_markup(None)
    except BadRequest:
        pass  # ya no tenía botones (toque repetido)


async def _ignore(session, job: Job) -> None:
    job.status = JobStatus.IGNORED
    await record_feedback(session, job, "ignore")
    await session.commit()


async def _send_cv(session, job: Job, chat_id, message) -> None:
    await message.reply_text("📄 Generando tu CV optimizado para esta vacante...")
    _, files = await get_or_generate(job)
    await record_feedback(session, job, "view_cv")
    await session.commit()
    await _send_files(chat_id, files, ["cv_pdf", "cv_docx"])
    if job.analysis and job.analysis.recommendations:
        await send_text("💡 <b>Recomendaciones</b>\n" + "\n".join(f"• {esc(r)}" for r in job.analysis.recommendations[:5]))


async def on_button(update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not _authorized(update):
        await query.answer("No autorizado")
        return
    action, _, raw_id = (query.data or "").partition(":")
    try:
        await query.answer()
    except BadRequest:
        # El servidor gratis se duerme: al despertar, Telegram entrega los toques viejos y ya no
        # acepta "answer". No pasa nada: igual se procesa lo que tocaste.
        log.info("telegram_late_callback", action=action)
    chat_id = update.effective_chat.id
    async with _job_locks.setdefault(raw_id, asyncio.Lock()), SessionLocal() as session:
        job = await session.get(Job, int(raw_id))
        if not job:
            await query.message.reply_text("La vacante ya no existe.")
            return

        if action == "ignore":
            await _ignore(session, job)
            await _remove_buttons(query)
            await query.message.reply_text(f"🗑️ Ignorada: {job.title}. Ajusté tus preferencias.")

        elif action == "cv":
            await _send_cv(session, job, chat_id, query.message)

        elif action == "apply":
            done = await session.scalar(select(AppModel).where(AppModel.job_id == job.id,
                                                               AppModel.status == ApplicationStatus.SUBMITTED))
            if done:
                await query.message.reply_text(f"Ya te postulaste a {job.title}. No envío nada otra vez.")
                return
            await _remove_buttons(query)  # evita un segundo toque mientras se envía
            await query.message.reply_text("⏳ Preparando tu postulación...")
            app = await prepare_application(session, job)
            await session.commit()
            d = app.documents
            to = contact_email(job)
            if to:
                try:
                    cv = await get_base_cv(session)
                    await send_application_email(to, d["application_email_subject"], d["application_email_body"],
                                                 cv, d["files"].get("cv_pdf"))
                except Exception as exc:  # noqa: BLE001 - se informa en Telegram
                    log.error("application_email_failed", job_id=job.id, error=str(exc))
                    app.status = ApplicationStatus.NEEDS_REVIEW
                    app.notes = f"Error enviando a {to}: {exc}"
                    await session.commit()
                    await query.message.reply_text(f"⚠️ No pude enviar el correo a {to}: {exc}",
                                                   reply_markup=submit_keyboard(job))
                    return
                mark_submitted(app)
                app.notes = f"Enviada por correo a {to}"
                await session.commit()
                await send_text(
                    f"✅ <b>Postulación enviada</b> a {esc(to)} con tu hoja de vida.\n"
                    f"<b>Asunto:</b> {esc(d['application_email_subject'])}\n"
                    "Tienes la copia en Enviados de tu Gmail."
                )
            else:
                cv = await get_base_cv(session)
                if cv:
                    await _app.bot.send_document(chat_id, InputFile(cv.content, filename=cv.filename))
                    await _send_files(chat_id, d["files"], ["cover_letter_docx"])
                else:
                    await _send_files(chat_id, d["files"], ["cv_pdf", "cover_letter_docx"])
                await send_text(
                    "ℹ️ Esta vacante no publica un correo de contacto, así que se postula en el portal. "
                    "Te dejo el texto listo para pegar.\n\n"
                    f"✉️ <b>Mensaje</b>\n{esc(d['application_email_body'])}\n\n"
                    f"💬 <b>LinkedIn</b>\n{esc(d['linkedin_message'])}"
                )
                await query.message.reply_text("Cuando termines en el portal, toca YA ME POSTULÉ.",
                                               reply_markup=submit_keyboard(job))
            if d.get("interview_prep"):
                await send_text("🎯 <b>Preparación de entrevista</b>\n" +
                                "\n".join(f"• {esc(q)}" for q in d["interview_prep"][:6]))

        elif action in ("submit", "sent"):
            app = await session.scalar(select(AppModel).where(AppModel.job_id == job.id))
            if not app:
                await query.message.reply_text("Primero toca POSTULARME para preparar los documentos.")
                return
            if action == "sent":
                mark_submitted(app)
                await session.commit()
                await _remove_buttons(query)
                await query.message.reply_text(f"📨 Registrada como enviada: {job.company} - {job.title}")
            else:
                await query.message.reply_text("🚀 Abriendo el formulario...")
                ok, reason, shot = await submit_application(session, app)
                await session.commit()
                await query.message.reply_text(("✅ " if ok else "⚠️ ") + reason)
                if shot and Path(shot).exists():
                    with open(shot, "rb") as fh:
                        await _app.bot.send_photo(chat_id, fh)


async def on_document(update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
    """Si me envías un PDF, lo guardo como tu hoja de vida para adjuntarla al postular."""
    if not _authorized(update):
        return
    doc = update.message.document
    if not doc or doc.mime_type != "application/pdf":
        await update.message.reply_text("Envíame tu hoja de vida en PDF.")
        return
    if doc.file_size and doc.file_size > 10 * 1024 * 1024:
        await update.message.reply_text("El PDF pesa más de 10 MB; envíame uno más liviano.")
        return
    data = bytes(await (await doc.get_file()).download_as_bytearray())
    async with SessionLocal() as session:
        await save_base_cv(session, doc.file_name or "Hoja_de_vida.pdf", data)
        await session.commit()
    await update.message.reply_text("📎 Guardé tu hoja de vida. La adjuntaré cuando toques POSTULARME.")


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Cualquier mensaje que no sea un comando: conversación libre u orden en lenguaje natural."""
    if not _authorized(update) or not update.message or not update.message.text:
        return
    await handle_message(update, context, update.message.text)


async def _reply_long(message, text: str) -> None:
    for i in range(0, len(text), 4000):
        await message.reply_text(text[i:i + 4000])


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    """Entiende el mensaje con la IA y ejecuta la orden. Postularse siempre pide confirmar con el botón."""
    from app.services import preferences
    from app.services.assistant import interpret

    message = update.message
    await message.chat.send_action("typing")
    act = await interpret(text)

    if act.action == "search":
        await cmd_search(update, context)
        return
    if act.action == "summary":
        await cmd_summary(update, context)
        return
    if act.action == "report":
        await cmd_report(update, context)
        return

    async with SessionLocal() as session:
        if act.action in ("ignore_job", "show_cv", "apply_job"):
            job = await session.get(Job, act.job_id) if act.job_id else None
            if not job:
                await message.reply_text("No encontré esa vacante. Dime el nombre o la empresa, o usa los botones del aviso.")
                return
            if act.action == "ignore_job":
                await _ignore(session, job)
                await message.reply_text(f"🗑️ Listo, ignoré: {job.title} ({job.company}). Ajusté tus preferencias.")
            elif act.action == "show_cv":
                await _send_cv(session, job, message.chat_id, message)
            else:
                await message.reply_text(format_job(job), parse_mode=ParseMode.HTML, disable_web_page_preview=True,
                                         reply_markup=job_keyboard(job.id))
                await message.reply_text("Para que no se envíe nada por error, confirma tocando ✅ POSTULARME arriba.")
            return

        if act.action == "add_query" and act.query:
            added = await preferences.add_query(session, act.query)
            await session.commit()
            await message.reply_text(f"🔎 Desde la próxima búsqueda también busco: {act.query}" if added
                                     else f"Ya estaba buscando «{act.query}».")
            return
        if act.action == "remove_query" and act.query:
            removed = await preferences.remove_query(session, act.query)
            await session.commit()
            await message.reply_text(f"Listo, ya no busco: {removed}" if removed
                                     else f"No tengo ninguna búsqueda parecida a «{act.query}».")
            return
        if act.action == "list_queries":
            queries = await preferences.search_queries(session)
            await message.reply_text("🔎 Estoy buscando:\n" + "\n".join(f"• {q}" for q in queries))
            return
        if act.action == "set_min_score" and act.value is not None:
            value = await preferences.set_notify_min_score(session, act.value)
            await session.commit()
            await message.reply_text(f"Listo, te aviso de vacantes con {value}% de compatibilidad o más.")
            return

    await _reply_long(message, act.reply)


async def on_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Notas de voz: se transcriben con Gemini y se tratan como un mensaje o un comando."""
    if not _authorized(update) or not update.message:
        return
    media = update.message.voice or update.message.audio
    if not media:
        return
    if media.duration and media.duration > 300:
        await update.message.reply_text("La nota dura más de 5 minutos; mándamela más corta.")
        return
    from app.services import llm

    await update.message.chat.send_action("typing")
    audio = bytes(await (await media.get_file()).download_as_bytearray())
    text = await llm.transcribe(audio, media.mime_type or "audio/ogg")
    if not text:
        await update.message.reply_text("No pude entender la nota de voz. ¿Me la repites o me la escribes?")
        return
    await update.message.reply_text(f"🎙️ Entendí: {text}")
    await handle_message(update, context, text)


def build_application() -> Application:
    s = get_settings()
    builder = Application.builder().token(s.telegram_bot_token)
    if s.telegram_webhook_url:
        builder = builder.updater(None)
    application = builder.build()
    application.add_handler(CommandHandler("start", cmd_start))
    application.add_handler(CommandHandler("buscar", cmd_search))
    application.add_handler(CommandHandler("resumen", cmd_summary))
    application.add_handler(CommandHandler("informe", cmd_report))
    application.add_handler(CallbackQueryHandler(on_button))
    application.add_handler(MessageHandler(filters.Document.ALL, on_document))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    application.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, on_voice))

    async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
        log.error("telegram_handler_error", error=str(context.error))
        if isinstance(update, Update) and update.effective_chat and is_authorized_chat(update.effective_chat.id):
            await context.bot.send_message(update.effective_chat.id, "⚠️ Ocurrió un error; quedó registrado en los logs.")

    application.add_error_handler(on_error)
    return application


BOT_DESCRIPTION = (
    "🤖 JobHunter AI: tu agente personal de empleo 24/7.\n"
    "Busco vacantes de ingeniería electrónica, embebidos, IoT, automatización y energías renovables "
    "en Antioquia y remoto, calculo tu compatibilidad ATS y preparo tu CV y carta para cada oferta.\n"
    "Pregúntame lo que quieras. Nada se envía sin tu autorización. ✅"
)
BOT_SHORT_DESCRIPTION = "Agente IA que busca vacantes y te prepara para cada postulación. 🔎⚡"
BOT_COMMANDS = [
    BotCommand("buscar", "Buscar vacantes ahora"),
    BotCommand("resumen", "Ver estadísticas"),
    BotCommand("informe", "Informe de mercado"),
    BotCommand("start", "Ayuda"),
]


async def _set_profile(bot) -> None:
    """Descripción, texto corto y menú de comandos del bot. Si falla, el bot sigue funcionando."""
    try:
        await bot.set_my_description(BOT_DESCRIPTION)
        await bot.set_my_short_description(BOT_SHORT_DESCRIPTION)
        await bot.set_my_commands(BOT_COMMANDS)
    except Exception as exc:  # noqa: BLE001
        log.warning("telegram_profile_failed", error=str(exc)[:200])


async def start_bot() -> None:
    global _app
    s = get_settings()
    if not s.telegram_bot_token:
        log.warning("telegram_disabled", reason="TELEGRAM_BOT_TOKEN vacío")
        return
    _app = build_application()
    await _app.initialize()
    await _app.start()
    await _set_profile(_app.bot)
    if s.telegram_webhook_url:
        await _app.bot.set_webhook(url=s.telegram_webhook_url, secret_token=s.telegram_webhook_secret or None,
                                   allowed_updates=["message", "callback_query"])
        log.info("telegram_webhook_set")
    else:
        await _app.bot.delete_webhook()
        await _app.updater.start_polling(allowed_updates=["message", "callback_query"])
        log.info("telegram_polling_started")


async def stop_bot() -> None:
    if _app:
        if _app.updater and _app.updater.running:
            await _app.updater.stop()
        await _app.stop()
        await _app.shutdown()


async def process_webhook_update(data: dict) -> None:
    if _app:
        await _app.process_update(Update.de_json(data, _app.bot))
