"""Unit tests for TemplateService."""

import pytest
import pytz
from datetime import datetime

from vinny_automate.models.schemas import Candidate, Consultant, Interview, Placement
from vinny_automate.services.template_service import TemplateService

SYDNEY_TZ = pytz.timezone("Australia/Sydney")


@pytest.fixture()
def svc():
    return TemplateService(
        interview_reminder_template=(
            "Hi {candidate_name}, interview for {job_title} at {company} "
            "tomorrow at {interview_time}. – {consultant_name}"
        ),
        placement_goodluck_template=(
            "Good luck {candidate_name} at {company} as {job_title}! – {consultant_name}"
        ),
    )


def _interview():
    return Interview(
        id="i1",
        candidate=Candidate(id="c1", name="Alice", phone="+61411111111"),
        job_id="j1",
        job_title="Dev",
        company="AcmeCo",
        consultant=Consultant(id="u1", name="Bob"),
        interview_datetime=datetime(2026, 6, 25, 14, 30, tzinfo=SYDNEY_TZ),
    )


def _placement():
    return Placement(
        id="p1",
        candidate=Candidate(id="c2", name="Charlie", phone="+61422222222"),
        job_id="j2",
        job_title="Analyst",
        company="BigCo",
        consultant=Consultant(id="u2", name="Dana"),
        start_date=datetime(2026, 6, 22, 8, 0, tzinfo=SYDNEY_TZ),
    )


class TestInterviewReminderTemplate:
    def test_renders_candidate_name(self, svc):
        msg = svc.render_interview_reminder(_interview())
        assert "Alice" in msg

    def test_renders_job_title(self, svc):
        msg = svc.render_interview_reminder(_interview())
        assert "Dev" in msg

    def test_renders_company(self, svc):
        msg = svc.render_interview_reminder(_interview())
        assert "AcmeCo" in msg

    def test_renders_interview_time(self, svc):
        msg = svc.render_interview_reminder(_interview())
        assert "2:30 PM" in msg

    def test_renders_consultant_name(self, svc):
        msg = svc.render_interview_reminder(_interview())
        assert "Bob" in msg


class TestPlacementGoodluckTemplate:
    def test_renders_candidate_name(self, svc):
        msg = svc.render_placement_goodluck(_placement())
        assert "Charlie" in msg

    def test_renders_company(self, svc):
        msg = svc.render_placement_goodluck(_placement())
        assert "BigCo" in msg

    def test_renders_job_title(self, svc):
        msg = svc.render_placement_goodluck(_placement())
        assert "Analyst" in msg

    def test_renders_consultant_name(self, svc):
        msg = svc.render_placement_goodluck(_placement())
        assert "Dana" in msg
