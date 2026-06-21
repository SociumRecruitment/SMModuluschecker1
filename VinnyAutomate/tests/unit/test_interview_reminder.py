"""Unit tests for InterviewReminderAutomation."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
import pytz

from vinny_automate.automations.interview_reminder import InterviewReminderAutomation
from vinny_automate.models.schemas import (
    AutomationType,
    Candidate,
    Consultant,
    Interview,
    SmsStatus,
)
from vinny_automate.services.twilio_service import SmsSendResult

SYDNEY_TZ = pytz.timezone("Australia/Sydney")
NOW = datetime(2026, 6, 24, 0, 0, tzinfo=timezone.utc)  # 24 hours before 10am Sydney


def _make_interview(phone="+61411000001"):
    return Interview(
        id="int-001",
        candidate=Candidate(id="cand-001", name="Jane", phone=phone),
        job_id="job-001",
        job_title="Engineer",
        company="Acme",
        consultant=Consultant(id="user-001", name="Bob"),
        interview_datetime=datetime(2026, 6, 25, 10, 0, tzinfo=SYDNEY_TZ),
    )


def _make_automation(vincere, sms_gateway, sms_log, template_service):
    return InterviewReminderAutomation(vincere, sms_gateway, sms_log, template_service)


class TestInterviewReminderHappyPath:
    def test_sends_sms_when_interview_in_window(
        self, mock_vincere, mock_sms_success, sms_log_service, template_service
    ):
        interview = _make_interview()
        mock_vincere.get_upcoming_interviews.return_value = [interview]

        auto = _make_automation(mock_vincere, mock_sms_success, sms_log_service, template_service)
        records = auto.run(now=NOW)

        assert len(records) == 1
        assert records[0].status == SmsStatus.SENT
        mock_sms_success.send.assert_called_once()

    def test_record_contains_correct_fields(
        self, mock_vincere, mock_sms_success, sms_log_service, template_service
    ):
        interview = _make_interview()
        mock_vincere.get_upcoming_interviews.return_value = [interview]

        auto = _make_automation(mock_vincere, mock_sms_success, sms_log_service, template_service)
        records = auto.run(now=NOW)
        r = records[0]

        assert r.candidate_id == "cand-001"
        assert r.job_id == "job-001"
        assert r.consultant_id == "user-001"
        assert r.twilio_sid == "SM123"
        assert r.twilio_status == "queued"
        assert r.automation_type == AutomationType.INTERVIEW_REMINDER

    def test_logs_activity_to_vincere(
        self, mock_vincere, mock_sms_success, sms_log_service, template_service
    ):
        mock_vincere.get_upcoming_interviews.return_value = [_make_interview()]
        auto = _make_automation(mock_vincere, mock_sms_success, sms_log_service, template_service)
        auto.run(now=NOW)
        mock_vincere.log_candidate_activity.assert_called_once()

    def test_vincere_activity_id_stored_on_record(
        self, mock_vincere, mock_sms_success, sms_log_service, template_service
    ):
        mock_vincere.get_upcoming_interviews.return_value = [_make_interview()]
        mock_vincere.log_candidate_activity.return_value = "act-999"

        auto = _make_automation(mock_vincere, mock_sms_success, sms_log_service, template_service)
        records = auto.run(now=NOW)
        assert records[0].vincere_activity_id == "act-999"

    def test_persisted_to_local_db(
        self, mock_vincere, mock_sms_success, sms_log_service, template_service
    ):
        mock_vincere.get_upcoming_interviews.return_value = [_make_interview()]
        auto = _make_automation(mock_vincere, mock_sms_success, sms_log_service, template_service)
        records = auto.run(now=NOW)
        assert records[0].id is not None


class TestDuplicatePrevention:
    def test_skips_when_already_sent(
        self, mock_vincere, mock_sms_success, sms_log_service, template_service
    ):
        mock_vincere.get_upcoming_interviews.return_value = [_make_interview()]
        auto = _make_automation(mock_vincere, mock_sms_success, sms_log_service, template_service)

        auto.run(now=NOW)  # first run – sends
        mock_sms_success.send.reset_mock()

        mock_vincere.get_upcoming_interviews.return_value = [_make_interview()]
        records = auto.run(now=NOW)  # second run – should skip

        assert records[0].status == SmsStatus.SKIPPED
        mock_sms_success.send.assert_not_called()


class TestEdgeCases:
    def test_no_interviews_returns_empty_list(
        self, mock_vincere, mock_sms_success, sms_log_service, template_service
    ):
        mock_vincere.get_upcoming_interviews.return_value = []
        auto = _make_automation(mock_vincere, mock_sms_success, sms_log_service, template_service)
        assert auto.run(now=NOW) == []

    def test_no_phone_number_skips_send(
        self, mock_vincere, mock_sms_success, sms_log_service, template_service
    ):
        mock_vincere.get_upcoming_interviews.return_value = [_make_interview(phone=None)]
        auto = _make_automation(mock_vincere, mock_sms_success, sms_log_service, template_service)
        records = auto.run(now=NOW)

        assert records[0].status == SmsStatus.SKIPPED
        mock_sms_success.send.assert_not_called()

    def test_twilio_failure_records_failed_status(
        self, mock_vincere, mock_sms_failure, sms_log_service, template_service
    ):
        mock_vincere.get_upcoming_interviews.return_value = [_make_interview()]
        auto = _make_automation(mock_vincere, mock_sms_failure, sms_log_service, template_service)
        records = auto.run(now=NOW)

        assert records[0].status == SmsStatus.FAILED
        assert records[0].error_detail == "Invalid number"

    def test_failed_send_not_marked_as_already_sent(
        self, mock_vincere, mock_sms_failure, sms_log_service, template_service
    ):
        """A failed send must not block future retries."""
        mock_vincere.get_upcoming_interviews.return_value = [_make_interview()]
        auto = _make_automation(mock_vincere, mock_sms_failure, sms_log_service, template_service)
        auto.run(now=NOW)

        assert not sms_log_service.already_sent(
            AutomationType.INTERVIEW_REMINDER, "cand-001", "job-001"
        )

    def test_vincere_activity_error_does_not_block_db_save(
        self, mock_vincere, mock_sms_success, sms_log_service, template_service
    ):
        mock_vincere.get_upcoming_interviews.return_value = [_make_interview()]
        mock_vincere.log_candidate_activity.return_value = None  # simulate Vincere error

        auto = _make_automation(mock_vincere, mock_sms_success, sms_log_service, template_service)
        records = auto.run(now=NOW)

        assert records[0].status == SmsStatus.SENT
        assert records[0].id is not None  # still saved locally
