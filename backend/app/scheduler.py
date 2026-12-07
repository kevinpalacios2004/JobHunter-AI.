"""Tareas periódicas: búsqueda cada 2 h, Gmail cada 30 min, informe los lunes 7:00 (hora Colombia)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import get_settings
from app.services.followup import check_inbox
from app.services.market import send_weekly_report
from app.services.pipeline import run_search_cycle


def build_scheduler() -> AsyncIOScheduler:
    s = get_settings()
    sched = AsyncIOScheduler(timezone=s.timezone, job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 600})
    sched.add_job(run_search_cycle, IntervalTrigger(hours=s.search_interval_hours), id="search",
                  next_run_time=datetime.now(ZoneInfo(s.timezone)) + timedelta(minutes=1))
    if s.gmail_user:
        sched.add_job(check_inbox, IntervalTrigger(minutes=s.email_check_minutes), id="inbox")
    sched.add_job(send_weekly_report, CronTrigger(day_of_week="mon", hour=7, minute=0), id="weekly_report")
    return sched
