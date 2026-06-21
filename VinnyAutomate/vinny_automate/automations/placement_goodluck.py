"""Automation: send a good-luck SMS at 8am on a candidate's placement start date."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from vinny_automate.models.schemas import AutomationType, Placement, SmsRecord, SmsStatus
from vinny_automate.services.sms_log_service import SmsLogService
from vinny_automate.services.template_service import TemplateService
from vinny_automate.services.twilio_service import SmsGateway
from vinny_automate.services.vincere import VincereClient

logger = logging.getLogger(__name__)


class PlacementGoodluckAutomation:
    """Polls Vincere for placements starting today and sends 8am good-luck SMS."""

    # Look for start dates within ±30 minutes of the scheduled 8am send
    WINDOW_MINUTES = 30

    def __init__(
        self,
        vincere: VincereClient,
        sms_gateway: SmsGateway,
        sms_log: SmsLogService,
        template: TemplateService,
    ):
        self._vincere = vincere
        self._sms = sms_gateway
        self._log = sms_log
        self._template = template

    def run(self, now: datetime | None = None) -> list[SmsRecord]:
        """Execute the good-luck check. Returns all records created this run."""
        now = now or datetime.now(tz=timezone.utc)
        window = timedelta(minutes=self.WINDOW_MINUTES)
        from_dt = now - window
        to_dt = now + window

        logger.info(
            "PlacementGoodluck: checking for placements starting between %s and %s",
            from_dt.isoformat(),
            to_dt.isoformat(),
        )

        placements = self._vincere.get_placements_starting_between(from_dt, to_dt)
        logger.info("Found %d placement(s) in window", len(placements))

        results: list[SmsRecord] = []
        for placement in placements:
            record = self._process(placement, now)
            results.append(record)
        return results

    def _process(self, placement: Placement, now: datetime) -> SmsRecord:
        candidate = placement.candidate
        automation = AutomationType.PLACEMENT_GOODLUCK

        # Duplicate guard
        if self._log.already_sent(automation, candidate.id, placement.job_id):
            logger.info(
                "SKIP placement_goodluck – already sent to candidate=%s job=%s",
                candidate.id,
                placement.job_id,
            )
            return SmsRecord(
                automation_type=automation,
                candidate_id=candidate.id,
                job_id=placement.job_id,
                consultant_id=placement.consultant.id,
                phone=candidate.phone or "",
                message_body="",
                status=SmsStatus.SKIPPED,
                sent_at=now,
            )

        if not candidate.phone:
            logger.warning(
                "SKIP placement_goodluck – no phone for candidate=%s", candidate.id
            )
            record = SmsRecord(
                automation_type=automation,
                candidate_id=candidate.id,
                job_id=placement.job_id,
                consultant_id=placement.consultant.id,
                phone="",
                message_body="",
                status=SmsStatus.SKIPPED,
                sent_at=now,
                error_detail="No phone number on file",
            )
            self._save_and_log(record, placement.job_id, placement.consultant.id)
            return record

        body = self._template.render_placement_goodluck(placement)
        result = self._sms.send(to=candidate.phone, body=body)

        record = SmsRecord(
            automation_type=automation,
            candidate_id=candidate.id,
            job_id=placement.job_id,
            consultant_id=placement.consultant.id,
            phone=candidate.phone,
            message_body=body,
            status=SmsStatus.SENT if result.success else SmsStatus.FAILED,
            sent_at=now,
            twilio_sid=result.sid,
            twilio_status=result.status,
            error_detail=result.error,
        )
        self._save_and_log(record, placement.job_id, placement.consultant.id)
        return record

    def _save_and_log(self, record: SmsRecord, job_id: str, consultant_id: str) -> None:
        vincere_note = self._build_vincere_note(record)
        activity_id = self._vincere.log_candidate_activity(
            candidate_id=record.candidate_id,
            job_id=job_id,
            consultant_id=consultant_id,
            note=vincere_note,
        )
        record.vincere_activity_id = activity_id
        self._log.save(record)

    @staticmethod
    def _build_vincere_note(record: SmsRecord) -> str:
        lines = [
            f"[VinnyAutomate] {record.automation_type.value.upper()}",
            f"Status   : {record.status.value}",
            f"Phone    : {record.phone}",
            f"Sent at  : {record.sent_at.isoformat()}",
        ]
        if record.message_body:
            lines.append(f"Message  : {record.message_body}")
        if record.twilio_sid:
            lines.append(f"Twilio SID: {record.twilio_sid}")
        if record.twilio_status:
            lines.append(f"Twilio status: {record.twilio_status}")
        if record.error_detail:
            lines.append(f"Error    : {record.error_detail}")
        return "\n".join(lines)
