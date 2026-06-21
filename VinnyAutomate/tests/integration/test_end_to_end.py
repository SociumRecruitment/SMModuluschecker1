"""Integration tests – real SQLite, all services wired together, Vincere + Twilio mocked."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
import pytz

from vinny_automate.automations.interview_reminder import InterviewReminderAutomation
from vinny_automate.automations.placement_goodluck import PlacementGoodluckAutomation
from vinny_automate.models.schemas import (
    AutomationType,
    Candidate,
    Consultant,
    Interview,
    Placement,
    SmsStatus,
)
from vinny_automate.services.sms_log_service import SmsLogService
from vinny_automate.services.template_service import TemplateService
from vinny_automate.services.twilio_service import SmsSendResult

SYDNEY_TZ = pytz.timezone("Australia/Sydney")
NOW = datetime(2026, 6, 24, 0, 0, tzinfo=timezone.utc)
NOW_8AM = datetime(2026, 6, 21, 22, 0, tzinfo=timezone.utc)


def _interview():
    return Interview(
        id="int-E2E",
        candidate=Candidate(id="cand-E2E", name="E2E User", phone="+61400000099"),
        job_id="job-E2E",
        job_title="Full Stack Dev",
        company="TestCo",
        consultant=Consultant(id="user-E2E", name="Recruiter One"),
        interview_datetime=datetime(2026, 6, 25, 10, 0, tzinfo=SYDNEY_TZ),
    )


def _placement():
    return Placement(
        id="place-E2E",
        candidate=Candidate(id="cand-E2E-P", name="Place User", phone="+61400000088"),
        job_id="job-E2E-P",
        job_title="QA Engineer",
        company="WidgetCo",
        consultant=Consultant(id="user-E2E-P", name="Recruiter Two"),
        start_date=datetime(2026, 6, 22, 8, 0, tzinfo=SYDNEY_TZ),
    )


class TestInterviewReminderE2E:
    def test_full_happy_path(self, db_session_factory, template_service):
        vincere = MagicMock()
        vincere.get_upcoming_interviews.return_value = [_interview()]
        vincere.log_candidate_activity.return_value = "act-e2e-001"

        sms = MagicMock()
        sms.send.return_value = SmsSendResult(success=True, sid="SM_E2E", status="sent")

        auto = InterviewReminderAutomation(
            vincere, sms, SmsLogService(db_session_factory), template_service
        )
        records = auto.run(now=NOW)

        assert records[0].status == SmsStatus.SENT
        assert records[0].twilio_sid == "SM_E2E"
        assert records[0].vincere_activity_id == "act-e2e-001"
        assert records[0].id is not None

    def test_note_body_contains_expected_fields(self, db_session_factory, template_service):
        vincere = MagicMock()
        vincere.get_upcoming_interviews.return_value = [_interview()]
        captured_notes: list[str] = []
        vincere.log_candidate_activity.side_effect = lambda **kw: (
            captured_notes.append(kw["note"]) or "act-001"
        )

        sms = MagicMock()
        sms.send.return_value = SmsSendResult(success=True, sid="SM_X", status="queued")

        auto = InterviewReminderAutomation(
            vincere, sms, SmsLogService(db_session_factory), template_service
        )
        auto.run(now=NOW)

        note = captured_notes[0]
        assert "INTERVIEW_REMINDER" in note
        assert "SM_X" in note
        assert "+61400000099" in note


class TestPlacementGoodluckE2E:
    def test_full_happy_path(self, db_session_factory, template_service):
        vincere = MagicMock()
        vincere.get_placements_starting_between.return_value = [_placement()]
        vincere.log_candidate_activity.return_value = "act-e2e-002"

        sms = MagicMock()
        sms.send.return_value = SmsSendResult(success=True, sid="SM_E2E_P", status="sent")

        auto = PlacementGoodluckAutomation(
            vincere, sms, SmsLogService(db_session_factory), template_service
        )
        records = auto.run(now=NOW_8AM)

        assert records[0].status == SmsStatus.SENT
        assert records[0].twilio_sid == "SM_E2E_P"
        assert records[0].vincere_activity_id == "act-e2e-002"

    def test_idempotent_across_multiple_runs(self, db_session_factory, template_service):
        vincere = MagicMock()
        vincere.get_placements_starting_between.return_value = [_placement()]
        vincere.log_candidate_activity.return_value = "act-001"

        sms = MagicMock()
        sms.send.return_value = SmsSendResult(success=True, sid="SM1", status="sent")

        log = SmsLogService(db_session_factory)
        auto = PlacementGoodluckAutomation(vincere, sms, log, template_service)

        auto.run(now=NOW_8AM)
        vincere.get_placements_starting_between.return_value = [_placement()]
        records = auto.run(now=NOW_8AM)

        assert records[0].status == SmsStatus.SKIPPED
        assert sms.send.call_count == 1  # sent exactly once across both runs
