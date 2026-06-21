"""Renders SMS message bodies from configurable templates."""

from __future__ import annotations

from vinny_automate.models.schemas import AutomationType, Interview, Placement


class TemplateService:
    def __init__(
        self,
        interview_reminder_template: str,
        placement_goodluck_template: str,
    ):
        self._templates = {
            AutomationType.INTERVIEW_REMINDER: interview_reminder_template,
            AutomationType.PLACEMENT_GOODLUCK: placement_goodluck_template,
        }

    def render_interview_reminder(self, interview: Interview) -> str:
        return self._templates[AutomationType.INTERVIEW_REMINDER].format(
            candidate_name=interview.candidate.name,
            job_title=interview.job_title,
            company=interview.company,
            interview_date=interview.interview_datetime.strftime("%A %-d %B %Y"),
            interview_time=interview.interview_datetime.strftime("%-I:%M %p"),
            consultant_name=interview.consultant.name,
        )

    def render_placement_goodluck(self, placement: Placement) -> str:
        return self._templates[AutomationType.PLACEMENT_GOODLUCK].format(
            candidate_name=placement.candidate.name,
            job_title=placement.job_title,
            company=placement.company,
            consultant_name=placement.consultant.name,
        )
