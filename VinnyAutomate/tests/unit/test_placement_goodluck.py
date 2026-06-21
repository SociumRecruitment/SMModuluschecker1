"""Unit tests for PlacementGoodluckAutomation."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
import pytz

from vinny_automate.automations.placement_goodluck import PlacementGoodluckAutomation
from vinny_automate.models.schemas import (
    AutomationType,
    Candidate,
    Consultant,
    Placement,
    SmsStatus,
)
from vinny_automate.services.twilio_service import SmsSendResult

SYDNEY_TZ = pytz.timezone("Australia/Sydney")
# Simulate scheduler firing at 08:00 Sydney on 22 June 2026
NOW_8AM = datetime(2026, 6, 21, 22, 0, tzinfo=timezone.utc)  # 08:00 AEST = 22:00 UTC prev day


def _make_placement(phone="+61411000001"):
    return Placement(
        id="place-001",
        candidate=Candidate(id="cand-001", name="Jane", phone=phone),
        job_id="job-002",
        job_title="Analyst",
        company="BigCo",
        consultant=Consultant(id="user-001", name="Bob"),
        start_date=datetime(2026, 6, 22, 8, 0, tzinfo=SYDNEY_TZ),
    )


def _make_automation(vincere, sms_gateway, sms_log, template_service):
    return PlacementGoodluckAutomation(vincere, sms_gateway, sms_log, template_service)


class TestPlacementGoodluckHappyPath:
    def test_sends_sms_on_start_date(
        self, mock_vincere, mock_sms_success, sms_log_service, template_service
    ):
        mock_vincere.get_placements_starting_between.return_value = [_make_placement()]
        auto = _make_automation(mock_vincere, mock_sms_success, sms_log_service, template_service)
        records = auto.run(now=NOW_8AM)

        assert len(records) == 1
        assert records[0].status == SmsStatus.SENT

    def test_record_contains_correct_fields(
        self, mock_vincere, mock_sms_success, sms_log_service, template_service
    ):
        mock_vincere.get_placements_starting_between.return_value = [_make_placement()]
        auto = _make_automation(mock_vincere, mock_sms_success, sms_log_service, template_service)
        r = auto.run(now=NOW_8AM)[0]

        assert r.candidate_id == "cand-001"
        assert r.job_id == "job-002"
        assert r.automation_type == AutomationType.PLACEMENT_GOODLUCK
        assert r.twilio_sid == "SM123"

    def test_logs_activity_to_vincere(
        self, mock_vincere, mock_sms_success, sms_log_service, template_service
    ):
        mock_vincere.get_placements_starting_between.return_value = [_make_placement()]
        auto = _make_automation(mock_vincere, mock_sms_success, sms_log_service, template_service)
        auto.run(now=NOW_8AM)
        mock_vincere.log_candidate_activity.assert_called_once()

    def test_persisted_to_local_db(
        self, mock_vincere, mock_sms_success, sms_log_service, template_service
    ):
        mock_vincere.get_placements_starting_between.return_value = [_make_placement()]
        auto = _make_automation(mock_vincere, mock_sms_success, sms_log_service, template_service)
        records = auto.run(now=NOW_8AM)
        assert records[0].id is not None


class TestDuplicatePrevention:
    def test_skips_on_second_run(
        self, mock_vincere, mock_sms_success, sms_log_service, template_service
    ):
        mock_vincere.get_placements_starting_between.return_value = [_make_placement()]
        auto = _make_automation(mock_vincere, mock_sms_success, sms_log_service, template_service)

        auto.run(now=NOW_8AM)
        mock_sms_success.send.reset_mock()
        mock_vincere.get_placements_starting_between.return_value = [_make_placement()]

        records = auto.run(now=NOW_8AM)
        assert records[0].status == SmsStatus.SKIPPED
        mock_sms_success.send.assert_not_called()


class TestEdgeCases:
    def test_no_placements_returns_empty(
        self, mock_vincere, mock_sms_success, sms_log_service, template_service
    ):
        mock_vincere.get_placements_starting_between.return_value = []
        auto = _make_automation(mock_vincere, mock_sms_success, sms_log_service, template_service)
        assert auto.run(now=NOW_8AM) == []

    def test_no_phone_skips_send(
        self, mock_vincere, mock_sms_success, sms_log_service, template_service
    ):
        mock_vincere.get_placements_starting_between.return_value = [_make_placement(phone=None)]
        auto = _make_automation(mock_vincere, mock_sms_success, sms_log_service, template_service)
        records = auto.run(now=NOW_8AM)
        assert records[0].status == SmsStatus.SKIPPED
        mock_sms_success.send.assert_not_called()

    def test_twilio_failure_records_failed_status(
        self, mock_vincere, mock_sms_failure, sms_log_service, template_service
    ):
        mock_vincere.get_placements_starting_between.return_value = [_make_placement()]
        auto = _make_automation(mock_vincere, mock_sms_failure, sms_log_service, template_service)
        records = auto.run(now=NOW_8AM)
        assert records[0].status == SmsStatus.FAILED

    def test_failed_send_allows_retry(
        self, mock_vincere, mock_sms_failure, sms_log_service, template_service
    ):
        mock_vincere.get_placements_starting_between.return_value = [_make_placement()]
        auto = _make_automation(mock_vincere, mock_sms_failure, sms_log_service, template_service)
        auto.run(now=NOW_8AM)

        assert not sms_log_service.already_sent(
            AutomationType.PLACEMENT_GOODLUCK, "cand-001", "job-002"
        )
