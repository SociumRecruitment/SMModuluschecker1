"""APScheduler wiring – sets up cron jobs for each automation."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import pytz
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from vinny_automate.automations.interview_reminder import InterviewReminderAutomation
from vinny_automate.automations.placement_goodluck import PlacementGoodluckAutomation
from vinny_automate.config import Settings

logger = logging.getLogger(__name__)


def build_scheduler(
    settings: Settings,
    interview_automation: InterviewReminderAutomation,
    placement_automation: PlacementGoodluckAutomation,
) -> BlockingScheduler:
    tz = pytz.timezone(settings.timezone)
    scheduler = BlockingScheduler(timezone=tz)

    # Interview reminder – runs on the configured polling interval
    scheduler.add_job(
        func=lambda: interview_automation.run(),
        trigger=CronTrigger(minute=settings.poll_cron_minutes, timezone=tz),
        id="interview_reminder",
        name="Interview 24-hour reminder",
        replace_existing=True,
    )

    # Placement good-luck – runs at 08:00 every day
    scheduler.add_job(
        func=lambda: placement_automation.run(),
        trigger=CronTrigger(hour=8, minute=0, timezone=tz),
        id="placement_goodluck",
        name="Placement day-one good-luck",
        replace_existing=True,
    )

    return scheduler
