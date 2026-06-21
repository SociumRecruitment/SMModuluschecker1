"""Unit tests for SmsLogService."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from vinny_automate.models.schemas import AutomationType, SmsRecord, SmsStatus
from vinny_automate.services.sms_log_service import SmsLogService


def _record(status=SmsStatus.SENT, candidate_id="c1", job_id="j1"):
    return SmsRecord(
        automation_type=AutomationType.INTERVIEW_REMINDER,
        candidate_id=candidate_id,
        job_id=job_id,
        consultant_id="u1",
        phone="+61411000001",
        message_body="Hello!",
        status=status,
        sent_at=datetime(2026, 6, 21, 10, 0, tzinfo=timezone.utc),
        twilio_sid="SM_abc",
        twilio_status="queued",
    )


class TestAlreadySent:
    def test_returns_false_when_no_records(self, sms_log_service):
        assert not sms_log_service.already_sent(
            AutomationType.INTERVIEW_REMINDER, "c1", "j1"
        )

    def test_returns_true_after_successful_save(self, sms_log_service):
        sms_log_service.save(_record(SmsStatus.SENT))
        assert sms_log_service.already_sent(AutomationType.INTERVIEW_REMINDER, "c1", "j1")

    def test_returns_false_for_failed_send(self, sms_log_service):
        sms_log_service.save(_record(SmsStatus.FAILED))
        assert not sms_log_service.already_sent(AutomationType.INTERVIEW_REMINDER, "c1", "j1")

    def test_returns_false_for_different_candidate(self, sms_log_service):
        sms_log_service.save(_record(SmsStatus.SENT, candidate_id="c1"))
        assert not sms_log_service.already_sent(AutomationType.INTERVIEW_REMINDER, "c2", "j1")

    def test_returns_false_for_different_job(self, sms_log_service):
        sms_log_service.save(_record(SmsStatus.SENT, job_id="j1"))
        assert not sms_log_service.already_sent(AutomationType.INTERVIEW_REMINDER, "c1", "j2")

    def test_different_automation_type_is_independent(self, sms_log_service):
        sms_log_service.save(_record(SmsStatus.SENT))
        # PLACEMENT_GOODLUCK is separate – should not be considered already sent
        assert not sms_log_service.already_sent(AutomationType.PLACEMENT_GOODLUCK, "c1", "j1")


class TestSave:
    def test_populates_id_after_save(self, sms_log_service):
        r = _record()
        sms_log_service.save(r)
        assert r.id is not None

    def test_duplicate_save_does_not_raise(self, sms_log_service):
        sms_log_service.save(_record())
        sms_log_service.save(_record())  # should be silently skipped

    def test_saves_all_fields(self, sms_log_service):
        r = _record()
        r.vincere_activity_id = "act-001"
        sms_log_service.save(r)
        history = sms_log_service.get_history(candidate_id="c1")
        assert len(history) == 1
        assert history[0].vincere_activity_id == "act-001"
        assert history[0].twilio_sid == "SM_abc"


class TestGetHistory:
    def test_returns_empty_list_initially(self, sms_log_service):
        assert sms_log_service.get_history() == []

    def test_filters_by_candidate(self, sms_log_service):
        sms_log_service.save(_record(candidate_id="c1"))
        sms_log_service.save(
            SmsRecord(
                automation_type=AutomationType.PLACEMENT_GOODLUCK,
                candidate_id="c2",
                job_id="j2",
                consultant_id="u1",
                phone="+61422222222",
                message_body="Hi!",
                status=SmsStatus.SENT,
                sent_at=datetime(2026, 6, 22, 8, 0, tzinfo=timezone.utc),
            )
        )
        assert len(sms_log_service.get_history(candidate_id="c1")) == 1

    def test_filters_by_automation_type(self, sms_log_service):
        sms_log_service.save(_record())
        result = sms_log_service.get_history(automation_type=AutomationType.PLACEMENT_GOODLUCK)
        assert result == []
