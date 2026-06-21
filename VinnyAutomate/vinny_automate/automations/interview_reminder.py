"""Automation: send an SMS reminder 24 hours before a scheduled interview."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from vinny_automate.models.schemas import AutomationType, Interview, SmsRecord, SmsStatus
from vinny_automate.services.sms_log_service import SmsLogService
from vinny_automate.services.template_service import TemplateService
from vinny_automate.services.twilio_service import SmsGateway
from vinny_automate.services.vincere import VincereClient

logger = logging.getLogger(__name__)


class InterviewReminderAutomation:
    """Polls Vincere for interviews starting ~24 h from now and sends SMS reminders."""

    # Lookahead window: interviews whose start time is between now+23h and now+25h
    WINDOW_BEFORE = timedelta(hours=23)
    WINDOW_AFTER = timedelta(hours=25)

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
        """Execute the reminder check. Returns all records created this run."""
        now = now or datetime.now(tz=timezone.utc)
        from_dt = now + self.WINDOW_BEFORE
        to_dt = now + self.WINDOW_AFTER

        logger.info(
            "InterviewReminder: checking for interviews between %s and %s",
            from_dt.isoformat(),
            to_dt.isoformat(),
        )

        interviews = self._vincere.get_upcoming_interviews(from_dt, to_dt)
        logger.info("Found %d interview(s) in window", len(interviews))

        results: list[SmsRecord] = []
        for interview in interviews:
            record = self._process(interview, now)
            results.append(record)
        return results

    def _process(self, interview: Interview, now: datetime) -> SmsRecord:
        candidate = interview.candidate
        automation = AutomationType.INTERVIEW_REMINDER

        # Duplicate guard
        if self._log.already_sent(automation, candidate.id, interview.job_id):
            logger.info(
                "SKIP interview_reminder – already sent to candidate=%s job=%s",
                candidate.id,
                interview.job_id,
            )
            return SmsRecord(
                automation_type=automation,
                candidate_id=candidate.id,
                job_id=interview.job_id,
                consultant_id=interview.consultant.id,
                phone=candidate.phone or "",
                message_body="",
                status=SmsStatus.SKIPPED,
                sent_at=now,
            )

        if not candidate.phone:
            logger.warning(
                "SKIP interview_reminder – no phone for candidate=%s", candidate.id
            )
            record = SmsRecord(
                automation_type=automation,
                candidate_id=candidate.id,
                job_id=interview.job_id,
                consultant_id=interview.consultant.id,
                phone="",
                message_body="",
                status=SmsStatus.SKIPPED,
                sent_at=now,
                error_detail="No phone number on file",
            )
            self._save_and_log(record, interview.job_id, interview.consultant.id)
            return record

        body = self._template.render_interview_reminder(interview)
        result = self._sms.send(to=candidate.phone, body=body)

        record = SmsRecord(
            automation_type=automation,
            candidate_id=candidate.id,
            job_id=interview.job_id,
            consultant_id=interview.consultant.id,
            phone=candidate.phone,
            message_body=body,
            status=SmsStatus.SENT if result.success else SmsStatus.FAILED,
            sent_at=now,
            twilio_sid=result.sid,
            twilio_status=result.status,
            error_detail=result.error,
        )
        self._save_and_log(record, interview.job_id, interview.consultant.id)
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
