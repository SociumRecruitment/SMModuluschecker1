"""Entry-point: wire up all services and start the scheduler."""

from __future__ import annotations

import argparse
import logging
import sys
from contextlib import suppress
from datetime import datetime, timezone

from vinny_automate.automations.interview_reminder import InterviewReminderAutomation
from vinny_automate.automations.placement_goodluck import PlacementGoodluckAutomation
from vinny_automate.config import get_settings
from vinny_automate.models.database import init_db
from vinny_automate.scheduler import build_scheduler
from vinny_automate.services.sms_log_service import SmsLogService
from vinny_automate.services.template_service import TemplateService
from vinny_automate.services.twilio_service import TwilioSmsGateway
from vinny_automate.services.vincere import VincereClient


def _configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def _build_services(settings):
    _, SessionLocal = init_db(settings.database_url)

    vincere = VincereClient(
        tenant_id=settings.vincere_tenant_id,
        api_key=settings.vincere_api_key,
        base_url=settings.vincere_api_base,
        timezone_name=settings.timezone,
    )

    sms_gateway = TwilioSmsGateway(
        account_sid=settings.twilio_account_sid,
        auth_token=settings.twilio_auth_token,
        from_number=settings.twilio_from_number,
    )

    sms_log = SmsLogService(SessionLocal)

    template = TemplateService(
        interview_reminder_template=settings.template_interview_reminder,
        placement_goodluck_template=settings.template_placement_goodluck,
    )

    interview_auto = InterviewReminderAutomation(vincere, sms_gateway, sms_log, template)
    placement_auto = PlacementGoodluckAutomation(vincere, sms_gateway, sms_log, template)

    return vincere, interview_auto, placement_auto


def cli() -> None:
    parser = argparse.ArgumentParser(description="VinnyAutomate – SMS scheduling daemon")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("run", help="Start the scheduler (blocking)")

    run_once = subparsers.add_parser("run-once", help="Fire all automations immediately and exit")
    run_once.add_argument(
        "--automation",
        choices=["interview", "placement", "all"],
        default="all",
    )

    args = parser.parse_args()
    settings = get_settings()
    _configure_logging(settings.log_level)
    logger = logging.getLogger(__name__)

    vincere, interview_auto, placement_auto = _build_services(settings)

    try:
        if args.command == "run":
            scheduler = build_scheduler(settings, interview_auto, placement_auto)
            logger.info("VinnyAutomate scheduler starting…")
            with suppress(KeyboardInterrupt, SystemExit):
                scheduler.start()
            logger.info("VinnyAutomate scheduler stopped.")

        elif args.command == "run-once":
            now = datetime.now(tz=timezone.utc)
            if args.automation in ("interview", "all"):
                records = interview_auto.run(now=now)
                logger.info("interview_reminder: %d record(s) processed", len(records))
            if args.automation in ("placement", "all"):
                records = placement_auto.run(now=now)
                logger.info("placement_goodluck: %d record(s) processed", len(records))

    finally:
        vincere.close()


if __name__ == "__main__":
    cli()
