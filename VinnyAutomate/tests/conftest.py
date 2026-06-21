"""Shared pytest fixtures."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
import pytz

from vinny_automate.models.database import Base, init_db
from vinny_automate.models.schemas import Candidate, Consultant, Interview, Placement
from vinny_automate.services.sms_log_service import SmsLogService
from vinny_automate.services.template_service import TemplateService
from vinny_automate.services.twilio_service import SmsSendResult

SYDNEY_TZ = pytz.timezone("Australia/Sydney")


# ── Database ────────────────────────────────────────────────────────────────────

@pytest.fixture()
def db_session_factory():
    """In-memory SQLite database, recreated per test."""
    _, SessionLocal = init_db("sqlite:///:memory:")
    return SessionLocal


@pytest.fixture()
def sms_log_service(db_session_factory):
    return SmsLogService(db_session_factory)


# ── Templates ────────────────────────────────────────────────────────────────────

@pytest.fixture()
def template_service():
    return TemplateService(
        interview_reminder_template=(
            "Hi {candidate_name}, reminder: {job_title} at {company} tomorrow at "
            "{interview_time}. – {consultant_name}"
        ),
        placement_goodluck_template=(
            "Hi {candidate_name}, good luck at {company} as {job_title}! – {consultant_name}"
        ),
    )


# ── Domain objects ────────────────────────────────────────────────────────────────

@pytest.fixture()
def candidate():
    return Candidate(id="cand-001", name="Jane Smith", phone="+61411000001")


@pytest.fixture()
def consultant():
    return Consultant(id="user-001", name="Bob Recruiter")


@pytest.fixture()
def interview(candidate, consultant):
    interview_dt = datetime(2026, 6, 25, 10, 0, tzinfo=SYDNEY_TZ)
    return Interview(
        id="int-001",
        candidate=candidate,
        job_id="job-001",
        job_title="Software Engineer",
        company="Acme Corp",
        consultant=consultant,
        interview_datetime=interview_dt,
    )


@pytest.fixture()
def placement(candidate, consultant):
    start_dt = datetime(2026, 6, 22, 8, 0, tzinfo=SYDNEY_TZ)
    return Placement(
        id="place-001",
        candidate=candidate,
        job_id="job-002",
        job_title="Data Analyst",
        company="BigCo",
        consultant=consultant,
        start_date=start_dt,
    )


# ── Mocks ─────────────────────────────────────────────────────────────────────────

@pytest.fixture()
def mock_vincere():
    m = MagicMock()
    m.get_upcoming_interviews.return_value = []
    m.get_placements_starting_between.return_value = []
    m.log_candidate_activity.return_value = "activity-001"
    return m


@pytest.fixture()
def mock_sms_success():
    gw = MagicMock()
    gw.send.return_value = SmsSendResult(success=True, sid="SM123", status="queued")
    return gw


@pytest.fixture()
def mock_sms_failure():
    gw = MagicMock()
    gw.send.return_value = SmsSendResult(success=False, error="Invalid number")
    return gw
