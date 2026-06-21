"""Twilio SMS service – thin wrapper that returns structured results."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

from twilio.base.exceptions import TwilioRestException
from twilio.rest import Client as TwilioClient

logger = logging.getLogger(__name__)


@dataclass
class SmsSendResult:
    success: bool
    sid: str | None = None
    status: str | None = None
    error: str | None = None


class SmsGateway(Protocol):
    """Interface so tests can inject a fake without touching Twilio."""

    def send(self, to: str, body: str) -> SmsSendResult: ...


class TwilioSmsGateway:
    """Production SMS gateway backed by the Twilio REST API."""

    def __init__(self, account_sid: str, auth_token: str, from_number: str):
        self._client = TwilioClient(account_sid, auth_token)
        self._from = from_number

    def send(self, to: str, body: str) -> SmsSendResult:
        try:
            message = self._client.messages.create(body=body, from_=self._from, to=to)
            logger.info("SMS sent to %s – SID=%s status=%s", to, message.sid, message.status)
            return SmsSendResult(success=True, sid=message.sid, status=message.status)
        except TwilioRestException as exc:
            logger.error("Twilio error sending to %s: %s", to, exc)
            return SmsSendResult(success=False, error=str(exc))
        except Exception as exc:
            logger.exception("Unexpected error sending SMS to %s", to)
            return SmsSendResult(success=False, error=str(exc))
