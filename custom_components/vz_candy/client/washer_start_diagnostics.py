"""Scoped, privacy-preserving diagnostics across a washer start and first status read."""

import asyncio
from collections.abc import Awaitable, Callable
import logging
import re
from typing import Any
from urllib.parse import parse_qsl
from uuid import uuid4

from .responses import CandyCommandHTTPError, CandyCommandRejected, WriteResult

_LOGGER = logging.getLogger("custom_components.vz_candy.washer_start")
_DIAGNOSTIC_WINDOW = 120


def _safe_parameter(params: dict[str, str], key: str) -> str:
    value = params.get(key, "-")
    return value if re.fullmatch(r"[0-9]{1,3}|-", value) else "invalid"


class WasherStartDiagnostics:
    """Associate one write attempt with the first genuine drying target response."""

    def __init__(self) -> None:
        self.pending: tuple[str, float] | None = None

    def observe(self, payload: dict[str, Any], clock: Callable[[], float]) -> None:
        """Capture a single DryT from genuine post-command washer telemetry."""
        if self.pending is None or not isinstance(payload, dict):
            return
        attempt, expires = self.pending
        washer_status = payload.get("statusLavatrice")
        if clock() >= expires:
            value = "not_observed"
        elif not isinstance(washer_status, dict) or "DryT" not in washer_status:
            return
        else:
            raw = washer_status["DryT"]
            if raw is None:
                value = "null"
            else:
                value = str(raw).strip()
                if not re.fullmatch(r"[0-9]{1,3}", value):
                    value = "invalid"
        self.pending = None
        _LOGGER.debug("Washer start id=%s first_DryT=%s", attempt, value)

    async def send(
        self,
        query_string: str,
        send_command: Callable[[str], Awaitable[WriteResult]],
        clock: Callable[[], float],
    ) -> WriteResult:
        """Send a start command with optional, scoped diagnostic logging."""
        if not _LOGGER.isEnabledFor(logging.DEBUG):
            return await send_command(query_string)
        if self.pending is not None:
            previous, _ = self.pending
            self.pending = None
            _LOGGER.debug("Washer start id=%s first_DryT=not_observed", previous)

        attempt = uuid4().hex
        params = dict(parse_qsl(query_string))
        outcome = "http_200_without_rejection"
        try:
            result = await send_command(query_string)
            if result is WriteResult.UNCONFIRMED:
                outcome = "unconfirmed"
        except CandyCommandRejected as err:
            outcome = f"firmware_rejected:{err.response}"
            raise
        except CandyCommandHTTPError as err:
            outcome = f"http_error:{err.status}"
            raise
        except asyncio.CancelledError:
            outcome = "cancelled"
            raise
        except Exception as err:
            # Exception messages can contain endpoint URLs or response bodies.
            outcome = f"error:{type(err).__name__}"
            raise
        else:
            return result
        finally:
            _LOGGER.debug(
                "Washer start id=%s PrNm=%s Option=%s Dry=%s outcome=%s",
                attempt,
                _safe_parameter(params, "PrNm"),
                _safe_parameter(params, "Option"),
                _safe_parameter(params, "Dry"),
                outcome,
            )
            if outcome != "cancelled":
                self.pending = (attempt, clock() + _DIAGNOSTIC_WINDOW)
