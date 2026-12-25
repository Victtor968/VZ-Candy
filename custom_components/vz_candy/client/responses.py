"""Typed firmware and HTTP failures and write acknowledgement validation."""

from collections.abc import Callable
from enum import Enum
from typing import Any

import aiohttp


class CandyCommandRejected(aiohttp.ClientError):
    """The appliance explicitly rejected a write command."""

    def __init__(self, response: str) -> None:
        self.response = response
        super().__init__(f"Appliance rejected the write command: {response}")


class CandyCommandHTTPError(ValueError):
    """The write endpoint returned an unsuccessful HTTP status."""

    def __init__(self, status: int) -> None:
        self.status = status
        super().__init__(f"Write command failed (HTTP {status})")


class CandyStatusNotReady(aiohttp.ClientError):
    """The appliance replied but did not yet provide telemetry."""


class CandyStatisticsNotReady(aiohttp.ClientError):
    """The statistics endpoint replied without providing counters."""


class CandyStatisticsPrepareRejected(Exception):
    """The statistics preparation request was explicitly rejected."""


class WriteResult(Enum):
    """Transport outcome only. Neither result proves physical execution."""

    ACKNOWLEDGED = "acknowledged"
    UNCONFIRMED = "unconfirmed"


def validate_write_response(
    text: str, decode: Callable[[str], dict[str, Any]], *, require_ack: bool = False
) -> WriteResult:
    """Reject explicit firmware errors while accepting legacy acknowledgements."""
    response = text.strip().strip("\x00").strip()
    if not response and not require_ack:
        return WriteResult.UNCONFIRMED
    try:
        reply = decode(response)
    except ValueError, TypeError:
        # Legacy firmware can return a plain-text acknowledgement.
        pass
    else:
        response = reply.get("response") if isinstance(reply, dict) else reply
    if isinstance(response, str):
        response = response.strip(" \t\r\n\x00").upper()
    if response in ("ERROR", "NO GET"):
        raise CandyCommandRejected(response)
    if response not in ("SUCCESS", "OK"):
        raise aiohttp.ClientError("Missing firmware confirmation")
    return WriteResult.ACKNOWLEDGED
