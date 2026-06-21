"""Shared data-transfer objects (plain dataclasses – no ORM coupling)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class AutomationType(str, Enum):
    INTERVIEW_REMINDER = "interview_reminder"
    PLACEMENT_GOODLUCK = "placement_goodluck"


class SmsStatus(str, Enum):
    SENT = "sent"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class Candidate:
    id: str
    name: str
    phone: str | None


@dataclass
class Consultant:
    id: str
    name: str


@dataclass
class Interview:
    id: str
    candidate: Candidate
    job_id: str
    job_title: str
    company: str
    consultant: Consultant
    interview_datetime: datetime  # timezone-aware


@dataclass
class Placement:
    id: str
    candidate: Candidate
    job_id: str
    job_title: str
    company: str
    consultant: Consultant
    start_date: datetime  # timezone-aware, normalised to 08:00 local time


@dataclass
class SmsRecord:
    """Represents one SMS send attempt (persisted locally and to Vincere)."""

    automation_type: AutomationType
    candidate_id: str
    job_id: str
    consultant_id: str
    phone: str
    message_body: str
    status: SmsStatus
    sent_at: datetime
    twilio_sid: str | None = None
    twilio_status: str | None = None
    vincere_activity_id: str | None = None
    error_detail: str | None = None
    # set after DB insert
    id: int | None = field(default=None, compare=False)
