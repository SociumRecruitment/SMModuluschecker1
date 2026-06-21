"""Vincere API client – reads interviews, placements, and posts activities."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

import httpx
import pytz

from vinny_automate.models.schemas import Candidate, Consultant, Interview, Placement

logger = logging.getLogger(__name__)

# Page size for list endpoints
_PAGE_SIZE = 100


class VincereError(Exception):
    """Raised when the Vincere API returns an unexpected response."""


class VincereClient:
    """Thin HTTP wrapper around the Vincere REST API v2."""

    def __init__(self, tenant_id: str, api_key: str, base_url: str, timezone_name: str = "UTC"):
        self._tenant_id = tenant_id
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._tz = pytz.timezone(timezone_name)
        self._client = httpx.Client(
            headers={
                "id-token": api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            timeout=30,
        )

    # ── Internal helpers ────────────────────────────────────────────────────────

    def _get(self, path: str, params: dict | None = None) -> Any:
        url = f"{self._base_url}{path}"
        response = self._client.get(url, params=params)
        if response.status_code >= 400:
            raise VincereError(f"GET {url} returned {response.status_code}: {response.text[:200]}")
        return response.json()

    def _post(self, path: str, body: dict) -> Any:
        url = f"{self._base_url}{path}"
        response = self._client.post(url, json=body)
        if response.status_code >= 400:
            raise VincereError(
                f"POST {url} returned {response.status_code}: {response.text[:200]}"
            )
        return response.json()

    def _paginate(self, path: str, extra_params: dict | None = None) -> list[dict]:
        """Collect all pages from a list endpoint."""
        results: list[dict] = []
        offset = 0
        while True:
            params = {"limit": _PAGE_SIZE, "offset": offset, **(extra_params or {})}
            data = self._get(path, params=params)
            items = data.get("result", data) if isinstance(data, dict) else data
            if not isinstance(items, list):
                break
            results.extend(items)
            if len(items) < _PAGE_SIZE:
                break
            offset += _PAGE_SIZE
        return results

    def _parse_epoch_ms(self, value: int | None) -> datetime | None:
        if value is None:
            return None
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc).astimezone(self._tz)

    # ── Public read API ─────────────────────────────────────────────────────────

    def get_upcoming_interviews(self, from_dt: datetime, to_dt: datetime) -> list[Interview]:
        """Return interviews whose start time falls within [from_dt, to_dt]."""
        from_ms = int(from_dt.timestamp() * 1000)
        to_ms = int(to_dt.timestamp() * 1000)
        raw = self._paginate(
            "/job/application/interview",
            {"start_from": from_ms, "start_to": to_ms},
        )
        interviews: list[Interview] = []
        for item in raw:
            try:
                interview = self._parse_interview(item)
                if interview:
                    interviews.append(interview)
            except Exception as exc:
                logger.warning("Skipping interview %s – parse error: %s", item.get("id"), exc)
        return interviews

    def get_placements_starting_between(
        self, from_dt: datetime, to_dt: datetime
    ) -> list[Placement]:
        """Return placements whose start_date falls within [from_dt, to_dt]."""
        from_ms = int(from_dt.timestamp() * 1000)
        to_ms = int(to_dt.timestamp() * 1000)
        raw = self._paginate(
            "/placement",
            {"start_date_from": from_ms, "start_date_to": to_ms},
        )
        placements: list[Placement] = []
        for item in raw:
            try:
                placement = self._parse_placement(item)
                if placement:
                    placements.append(placement)
            except Exception as exc:
                logger.warning("Skipping placement %s – parse error: %s", item.get("id"), exc)
        return placements

    def get_candidate(self, candidate_id: str) -> dict:
        return self._get(f"/candidate/{candidate_id}")

    # ── Activity logging ────────────────────────────────────────────────────────

    def log_candidate_activity(
        self,
        *,
        candidate_id: str,
        job_id: str,
        consultant_id: str,
        note: str,
    ) -> str | None:
        """Post a note/activity to the candidate's timeline in Vincere.

        Returns the created activity ID (or None if unavailable).
        """
        payload = {
            "activityType": "NOTE",
            "description": note,
            "jobId": job_id,
            "candidateId": candidate_id,
            "userId": consultant_id,
        }
        try:
            result = self._post(f"/candidate/{candidate_id}/activity", payload)
            return str(result.get("id", ""))
        except VincereError as exc:
            logger.error("Failed to log activity to Vincere for candidate %s: %s", candidate_id, exc)
            return None

    # ── Private parsers ─────────────────────────────────────────────────────────

    def _parse_interview(self, item: dict) -> Interview | None:
        start_ts = item.get("start_time") or item.get("interview_starttime")
        interview_dt = self._parse_epoch_ms(start_ts)
        if interview_dt is None:
            return None

        candidate_data = item.get("candidate") or {}
        candidate = Candidate(
            id=str(candidate_data.get("id") or item.get("candidate_id", "")),
            name=candidate_data.get("name") or candidate_data.get("full_name", "Candidate"),
            phone=candidate_data.get("mobile") or candidate_data.get("phone"),
        )

        consultant_data = item.get("owner") or item.get("consultant") or {}
        consultant = Consultant(
            id=str(consultant_data.get("id") or item.get("owner_id", "")),
            name=consultant_data.get("name") or consultant_data.get("full_name", "Your Consultant"),
        )

        job_data = item.get("job") or {}
        company_data = item.get("company") or job_data.get("company") or {}

        return Interview(
            id=str(item.get("id", "")),
            candidate=candidate,
            job_id=str(job_data.get("id") or item.get("job_id", "")),
            job_title=job_data.get("title") or item.get("job_title", ""),
            company=company_data.get("name") or item.get("company_name", ""),
            consultant=consultant,
            interview_datetime=interview_dt,
        )

    def _parse_placement(self, item: dict) -> Placement | None:
        start_ts = item.get("start_date")
        start_dt = self._parse_epoch_ms(start_ts)
        if start_dt is None:
            return None

        # Normalise to 08:00 on start date in local timezone
        start_8am = start_dt.replace(hour=8, minute=0, second=0, microsecond=0)

        candidate_data = item.get("candidate") or {}
        candidate = Candidate(
            id=str(candidate_data.get("id") or item.get("candidate_id", "")),
            name=candidate_data.get("name") or candidate_data.get("full_name", "Candidate"),
            phone=candidate_data.get("mobile") or candidate_data.get("phone"),
        )

        consultant_data = item.get("owner") or item.get("consultant") or {}
        consultant = Consultant(
            id=str(consultant_data.get("id") or item.get("owner_id", "")),
            name=consultant_data.get("name") or consultant_data.get("full_name", "Your Consultant"),
        )

        job_data = item.get("job") or {}
        company_data = item.get("company") or job_data.get("company") or {}

        return Placement(
            id=str(item.get("id", "")),
            candidate=candidate,
            job_id=str(job_data.get("id") or item.get("job_id", "")),
            job_title=job_data.get("title") or item.get("job_title", ""),
            company=company_data.get("name") or item.get("company_name", ""),
            consultant=consultant,
            start_date=start_8am,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
