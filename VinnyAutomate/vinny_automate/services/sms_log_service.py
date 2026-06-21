"""Local database service for persisting SMS records and checking duplicates."""

from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from vinny_automate.models.database import SmsLog
from vinny_automate.models.schemas import AutomationType, SmsRecord, SmsStatus

logger = logging.getLogger(__name__)


class SmsLogService:
    """Handles all reads/writes to the local sms_log table."""

    def __init__(self, session_factory):
        self._session_factory = session_factory

    def already_sent(self, automation_type: AutomationType, candidate_id: str, job_id: str) -> bool:
        """Return True if a successful SMS was already sent for this automation/candidate/job."""
        with self._session_factory() as session:
            exists = (
                session.query(SmsLog)
                .filter_by(
                    automation_type=automation_type.value,
                    candidate_id=candidate_id,
                    job_id=job_id,
                    status=SmsStatus.SENT.value,
                )
                .first()
            )
            return exists is not None

    def save(self, record: SmsRecord) -> SmsRecord:
        """Persist an SmsRecord and return it with id populated."""
        log = SmsLog(
            automation_type=record.automation_type.value,
            candidate_id=record.candidate_id,
            job_id=record.job_id,
            consultant_id=record.consultant_id,
            phone=record.phone,
            message_body=record.message_body,
            status=record.status.value,
            sent_at=record.sent_at,
            twilio_sid=record.twilio_sid,
            twilio_status=record.twilio_status,
            vincere_activity_id=record.vincere_activity_id,
            error_detail=record.error_detail,
        )
        try:
            with self._session_factory() as session:
                session.add(log)
                session.commit()
                session.refresh(log)
                record.id = log.id
        except IntegrityError:
            logger.warning(
                "Duplicate sms_log entry for %s / candidate=%s / job=%s – skipped DB insert.",
                record.automation_type,
                record.candidate_id,
                record.job_id,
            )
        return record

    def get_history(
        self,
        candidate_id: str | None = None,
        automation_type: AutomationType | None = None,
        limit: int = 100,
    ) -> list[SmsLog]:
        with self._session_factory() as session:
            q = session.query(SmsLog)
            if candidate_id:
                q = q.filter_by(candidate_id=candidate_id)
            if automation_type:
                q = q.filter_by(automation_type=automation_type.value)
            return q.order_by(SmsLog.sent_at.desc()).limit(limit).all()
