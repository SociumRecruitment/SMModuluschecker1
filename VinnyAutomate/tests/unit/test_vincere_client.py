"""Unit tests for VincereClient parsing logic (no real HTTP calls)."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
import pytz

from vinny_automate.services.vincere import VincereClient, VincereError

SYDNEY_TZ = pytz.timezone("Australia/Sydney")


@pytest.fixture()
def client():
    c = VincereClient(
        tenant_id="test",
        api_key="key",
        base_url="https://test.vincere.io/api/v2",
        timezone_name="Australia/Sydney",
    )
    return c


class TestParseEpochMs:
    def test_none_returns_none(self, client):
        assert client._parse_epoch_ms(None) is None

    def test_converts_epoch_ms_to_aware_datetime(self, client):
        # 2026-06-25 00:00:00 UTC = 1782518400000 ms
        epoch_ms = 1782518400000
        result = client._parse_epoch_ms(epoch_ms)
        assert result is not None
        assert result.tzinfo is not None
        # Should be in Sydney TZ
        assert result.utcoffset() is not None


class TestParseInterview:
    def _raw(self):
        return {
            "id": "int-99",
            "start_time": 1782604200000,  # some epoch ms
            "candidate": {"id": "c1", "name": "Alice", "mobile": "+61411111111"},
            "owner": {"id": "u1", "name": "Bob"},
            "job": {"id": "j1", "title": "Dev", "company": {"name": "Acme"}},
        }

    def test_returns_interview_object(self, client):
        result = client._parse_interview(self._raw())
        assert result is not None
        assert result.id == "int-99"
        assert result.candidate.id == "c1"
        assert result.candidate.phone == "+61411111111"

    def test_returns_none_when_no_start_time(self, client):
        raw = self._raw()
        del raw["start_time"]
        assert client._parse_interview(raw) is None

    def test_parses_job_title(self, client):
        result = client._parse_interview(self._raw())
        assert result.job_title == "Dev"

    def test_parses_company_name(self, client):
        result = client._parse_interview(self._raw())
        assert result.company == "Acme"


class TestParsePlacement:
    def _raw(self):
        return {
            "id": "place-77",
            "start_date": 1782604200000,
            "candidate": {"id": "c2", "name": "Charlie", "mobile": "+61422222222"},
            "owner": {"id": "u2", "name": "Dana"},
            "job": {"id": "j2", "title": "Analyst", "company": {"name": "BigCo"}},
        }

    def test_returns_placement_object(self, client):
        result = client._parse_placement(self._raw())
        assert result is not None
        assert result.id == "place-77"

    def test_normalises_to_8am(self, client):
        result = client._parse_placement(self._raw())
        assert result.start_date.hour == 8
        assert result.start_date.minute == 0

    def test_returns_none_when_no_start_date(self, client):
        raw = self._raw()
        del raw["start_date"]
        assert client._parse_placement(raw) is None


class TestGetUpcomingInterviews:
    def test_calls_correct_endpoint(self, client):
        with patch.object(client, "_paginate", return_value=[]) as mock_paginate:
            from_dt = datetime(2026, 6, 24, tzinfo=timezone.utc)
            to_dt = datetime(2026, 6, 25, tzinfo=timezone.utc)
            client.get_upcoming_interviews(from_dt, to_dt)
            mock_paginate.assert_called_once_with(
                "/job/application/interview",
                {
                    "start_from": int(from_dt.timestamp() * 1000),
                    "start_to": int(to_dt.timestamp() * 1000),
                },
            )

    def test_skips_malformed_items_without_raising(self, client):
        with patch.object(client, "_paginate", return_value=[{"id": "bad", "no_start": True}]):
            result = client.get_upcoming_interviews(
                datetime(2026, 6, 24, tzinfo=timezone.utc),
                datetime(2026, 6, 25, tzinfo=timezone.utc),
            )
            assert result == []


class TestLogCandidateActivity:
    def test_returns_activity_id_on_success(self, client):
        with patch.object(client, "_post", return_value={"id": "act-001"}):
            result = client.log_candidate_activity(
                candidate_id="c1",
                job_id="j1",
                consultant_id="u1",
                note="Test note",
            )
            assert result == "act-001"

    def test_returns_none_on_vincere_error(self, client):
        with patch.object(client, "_post", side_effect=VincereError("fail")):
            result = client.log_candidate_activity(
                candidate_id="c1", job_id="j1", consultant_id="u1", note="note"
            )
            assert result is None
