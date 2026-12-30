import asyncio
from collections.abc import Callable, Generator
from contextlib import contextmanager
from contextvars import ContextVar
import json
from json import JSONDecodeError
import logging
import math
from pathlib import Path
from time import monotonic
from typing import Any

import aiohttp
from aiohttp import ClientSession
from aiolimiter import AsyncLimiter
import backoff

from ..model_profiles import HOURLY_DELAY_IDLE_SENTINEL
from .codec import _xor_encrypt, decrypt
from .model import (
    DownloadableProgram as DownloadableProgram,
    WasherDryerDryTarget as WasherDryerDryTarget,
    WashingMachineStatistics,
    WashingMachineStatus,
    WashingMachineWashProgram as WashingMachineWashProgram,
    load_downloadable_programs as load_downloadable_programs,
)
from .responses import (
    CandyCommandHTTPError as CandyCommandHTTPError,
    CandyCommandRejected as CandyCommandRejected,
    CandyStatisticsNotReady as CandyStatisticsNotReady,
    CandyStatisticsPrepareRejected as CandyStatisticsPrepareRejected,
    CandyStatusNotReady as CandyStatusNotReady,
    WriteResult,
    validate_write_response,
)
from .washer_start_diagnostics import WasherStartDiagnostics

_LOGGER = logging.getLogger(__name__)


_raw_parent_map = json.loads(
    (Path(__file__).parent / "parent_to_program.json").read_text(encoding="utf-8")
)
_PARENT_TO_PROGRAM: dict[int, list[str]] = {}
for _entry in sorted(_raw_parent_map, key=lambda e: e["Priority"]):
    _PARENT_TO_PROGRAM.setdefault(_entry["Output"], []).append(_entry["Name"])
del _raw_parent_map, _entry


def parse_wash_programs(raw: list[dict[str, Any]]) -> list[WashingMachineWashProgram]:
    """Parse and filter the raw program list stored in a config entry."""
    programs = [WashingMachineWashProgram.from_dict(p) for p in raw]
    return [p for p in programs if p.position != 0]


def resolve_downloadable_programs(
    programs: list[DownloadableProgram],
    standard_programs: list[WashingMachineWashProgram],
    *,
    cbdo: bool = False,
    reject_nonwashing: bool = False,
) -> list[tuple[DownloadableProgram, WashingMachineWashProgram]]:
    """Match each downloadable program to its base standard program via parentToProgram.json.

    parent is an Output index in parentToProgram.json, not a position. The app walks the
    priority-ordered list of program names for that output and picks the first one present
    in the device's own catalog. Check the type *after* this walk so a bad
    parent can never silently redirect the recipe to a lower-priority program.
    """
    parent_map = _PARENT_TO_PROGRAM
    # Build lookup by full API name (parentToProgram.json uses full names with prefix)
    _PREFIXES = ("DUAL_WM_WD_PROGRAM_NAME_", "DUAL_WM_WD_")
    name_to_prog: dict[str, WashingMachineWashProgram] = {}
    for p in standard_programs:
        # p.name is already stripped; reconstruct the full name for each possible prefix
        for prefix in _PREFIXES:
            name_to_prog[prefix + p.name] = p

    result = []
    for dl in programs:
        candidates = parent_map.get(dl.parent, [])
        base = next((name_to_prog[n] for n in candidates if n in name_to_prog), None)
        if base is None and cbdo and dl.parent == 6:
            # The CBDO catalog uses this alias after all inherited candidates.
            base = name_to_prog.get("DUAL_WM_WD_PROGRAM_NAME_RAPID_30")
        if base is None:
            _LOGGER.warning(
                "Downloadable program %s (parent=%d) did not match any standard program",
                dl.name,
                dl.parent,
            )
            continue
        if cbdo and base.program_type != "W":
            # Reject fresh imports. Hide unsafe recipes in pre-existing entries,
            # without disabling the washer's remaining valid controls.
            if reject_nonwashing:
                raise ValueError("A washing recipe requires a washing program")
            continue
        result.append((dl, base))
    return result


# Some devices reportedly can't handle too frequent requests and respond with BAD_REQUEST
# This global limiter makes sure we don't call the API too fast
# https://github.com/ofalvai/home-assistant-candy/issues/61
_LIMITER = AsyncLimiter(max_rate=1, time_period=3)

# Timeout for local appliance HTTP communications (Espressif lwIP socket safety)
DEFAULT_CLIENT_TIMEOUT = aiohttp.ClientTimeout(total=5.0, connect=2.0, sock_read=3.0)

# Status, write acknowledgements and statistics are small register documents.
# Bound decoded response bytes, including chunked and compressed responses.
_MAX_RESPONSE_BYTES = 64 * 1024


async def _read_limited_response(response: aiohttp.ClientResponse) -> bytes:
    try:
        await response.content.readexactly(_MAX_RESPONSE_BYTES + 1)
    except asyncio.IncompleteReadError as exc:
        return exc.partial
    raise aiohttp.ClientError("Appliance response exceeds maximum size")


# Mandatory settling delay between http-prepareStatistics.json and http-getStatistics.json
# Reduced from APK StatisticsManager.PREPARATION_INTERVAL_SECONDS = 15 to 10s to limit _lock hold time
STATISTICS_PREPARATION_DELAY = 10.0


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject duplicate fields, including nested and escaped spellings."""
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return result


def _finite_number(text: str) -> float:
    """Reject explicit non-JSON constants and decimal exponents that overflow."""
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("Non-finite JSON number")
    return value


def parse_json_value(text: str) -> Any:
    """Apply the same unambiguous JSON rules to catalogs and appliance data."""
    try:
        decoded = json.loads(
            text,
            object_pairs_hook=_unique_fields,
            parse_float=_finite_number,
            parse_constant=_finite_number,
        )
    except (RecursionError, OverflowError) as err:
        raise ValueError("JSON outside decoder limits") from err
    return decoded


def parse_json_object(text: str) -> dict[str, Any]:
    """Require a JSON object at the local protocol boundary."""
    decoded = parse_json_value(text)
    if not isinstance(decoded, dict):
        raise TypeError("Expected a JSON object")
    return decoded


def _parse_json_safe(text: str | bytes) -> dict[str, Any]:
    """Remove firmware-specific padding before decoding a reply."""
    if isinstance(text, bytes):
        text = text.decode("utf-8")
    return parse_json_object(text.strip().strip("\x00").strip())


def _validate_read_response(payload: dict[str, Any], field: str) -> None:
    """Reject data accompanied by a refusal or an ambiguous reply."""
    if field in payload and "response" in payload:
        reply = payload["response"]
        if not isinstance(reply, str) or reply.strip(" \t\r\n\x00").upper() not in (
            "OK",
            "SUCCESS",
        ):
            raise ValueError("Conflicting appliance data and response")


async def prevent_write_replay(
    request: aiohttp.ClientRequest,
    handler: aiohttp.ClientHandlerType,
) -> aiohttp.ClientResponse:
    """Make post-connect failures final for the firmware's state-changing GET.

    aiohttp treats GET as idempotent and can resend it *inside* one get() call.
    Stop this at the middleware boundary, before the session's retry loop.
    Preserve a definite connection failure and normal read retry semantics.
    """
    if request.url.path != "/http-write.json":
        return await handler(request)
    try:
        return await handler(request)
    except aiohttp.ClientConnectorError:
        raise
    except aiohttp.ClientOSError, aiohttp.ServerDisconnectedError:
        raise aiohttp.ClientError("Appliance command outcome unknown") from None


class CandyClient:
    def __init__(
        self,
        session: ClientSession,
        device_ip: str,
        encryption_key: str,
        use_encryption: bool,
        interface_type: str,
        *,
        write_enabled: bool = False,
        cbdo: bool = True,
        remaining_time_in_minutes: bool = True,
        delay_in_hours: bool = True,
        strict_legacy_statistics_prepare: bool = True,
        idle_delay_sentinel: int | None = HOURLY_DELAY_IDLE_SENTINEL,
    ):
        # Owned by HA. Control entries inject prevent_write_replay at creation.
        self.session = session
        self.device_ip = device_ip
        self.encryption_key = encryption_key
        self.use_encryption = use_encryption
        self.interface_type = interface_type
        if (
            not cbdo
            or interface_type.strip().upper() != "3D_DUAL"
            or (use_encryption and not encryption_key)
        ):
            raise ValueError("Invalid CBDO client profile")
        self._write_enabled = write_enabled
        self.remaining_time_in_minutes = remaining_time_in_minutes
        self.delay_in_hours = delay_in_hours
        self.idle_delay_sentinel = idle_delay_sentinel
        self.strict_legacy_statistics_prepare = strict_legacy_statistics_prepare
        self._lock = asyncio.Lock()
        self._command_guard: ContextVar[Callable[[], None] | None] = ContextVar(
            "vz_candy_command_guard", default=None
        )
        self._washer_start_diagnostics = WasherStartDiagnostics()

    @backoff.on_exception(backoff.expo, aiohttp.ClientError, max_tries=3, logger=None)
    @backoff.on_exception(backoff.expo, TimeoutError, max_tries=3, logger=None)
    async def status_with_retry(self) -> WashingMachineStatus:
        return await self.status()

    async def _fetch_and_decode_endpoint_unlocked(self, url: str) -> dict[str, Any]:
        """Fetch an endpoint URL, decrypt if needed, and parse JSON payload (assumes lock held)."""
        async with (
            _LIMITER,
            self.session.get(
                url,
                headers={"Connection": "close"},
                allow_redirects=False,
                timeout=DEFAULT_CLIENT_TIMEOUT,
            ) as resp,
        ):
            if resp.status != 200:
                raise ValueError(f"Appliance read failed (HTTP {resp.status})")
            return self._decode_response_payload(
                (await _read_limited_response(resp)).decode("utf-8")
            )

    def _decode_response_payload(self, text: str) -> dict[str, Any]:
        """Decode a plaintext or encrypted JSON appliance response."""
        if self.use_encryption:
            resp_text = text.strip().strip("\x00").strip()
            if resp_text.startswith("{") and resp_text.endswith("}"):
                return _parse_json_safe(resp_text)
            decrypted_text = decrypt(
                self.encryption_key.encode(), bytes.fromhex(resp_text)
            )
            return _parse_json_safe(decrypted_text)

        return _parse_json_safe(text)

    async def _fetch_and_decode_endpoint(self, url: str) -> dict[str, Any]:
        """Fetch an endpoint URL with mutual exclusion serialization."""
        async with self._lock:
            return await self._fetch_and_decode_endpoint_unlocked(url)

    async def fetch_raw_status(self) -> dict[str, Any]:
        """Fetch raw JSON telemetry payload from /http-read.json."""
        url = _status_url(self.device_ip, self.use_encryption)
        payload = await self._fetch_and_decode_endpoint(url)
        _validate_read_response(payload, "statusLavatrice")
        self._washer_start_diagnostics.observe(payload, monotonic)
        return payload

    @property
    def _pending_washer_start(self) -> tuple[str, float] | None:
        """Expose the pending diagnostic attempt for existing local callers."""
        return self._washer_start_diagnostics.pending

    async def _fetch_legacy_raw_statistics(self) -> dict[str, Any]:
        """Fetch statistics via legacy prepareStatistics -> getStatistics handshake atomically."""
        async with self._lock:
            prepare_url = _prepare_statistics_url(self.device_ip, self.use_encryption)
            async with (
                _LIMITER,
                self.session.get(
                    prepare_url,
                    headers={"Connection": "close"},
                    allow_redirects=False,
                    timeout=DEFAULT_CLIENT_TIMEOUT,
                ) as resp,
            ):
                if resp.status != 200:
                    raise ValueError(
                        f"Statistics preparation failed (HTTP {resp.status})"
                    )
                try:
                    validate_write_response(
                        (await _read_limited_response(resp)).decode("utf-8"),
                        self._decode_response_payload,
                    )
                except CandyCommandRejected as exc:
                    raise CandyStatisticsPrepareRejected(
                        "Statistics not available"
                    ) from exc

            if STATISTICS_PREPARATION_DELAY > 0:
                await asyncio.sleep(STATISTICS_PREPARATION_DELAY)

            url = _statistics_url(self.device_ip, self.use_encryption)
            return await self._fetch_and_decode_endpoint_unlocked(url)

    async def fetch_raw_statistics(self) -> dict[str, Any]:
        """Fetch statistics counters payload according to interface protocol."""
        return await self._fetch_legacy_raw_statistics()

    async def status(self) -> WashingMachineStatus:
        resp_json = await self.fetch_raw_status()
        _LOGGER.debug("Received appliance status response")

        if any(
            field in resp_json
            for field in ("statusTD", "statusDWash", "statusForno", "statusWCool")
        ) or (
            "statusLavatrice" not in resp_json and resp_json.get("response") != "NO GET"
        ):
            raise ValueError("Unexpected status for a CBDO washer-dryer")
        if "statusLavatrice" in resp_json:
            status = WashingMachineStatus.from_json(
                resp_json["statusLavatrice"],
                remaining_time_in_minutes=self.remaining_time_in_minutes,
                delay_in_hours=self.delay_in_hours,
                idle_delay_sentinel=self.idle_delay_sentinel,
            )
            if status.unrecognized_phase is not None:
                # The parser retains diagnostic information. It must not renew
                # command eligibility or present an unknown phase as confirmed.
                raise ValueError("Unrecognized washer phase")
        else:
            # Seen when the appliance wakes up. Makes read retry safe without
            # confusing an explicit firmware response with a network outage.
            raise CandyStatusNotReady("Appliance status not ready (NO GET)")

        return status

    async def send_washer_start(self, query_string: str) -> WriteResult:
        """Send a start command with optional, scoped diagnostic logging."""
        return await self._washer_start_diagnostics.send(
            query_string, self.send_command, monotonic
        )

    @contextmanager
    def command_guard(self, validate: Callable[[], None]) -> Generator[None]:
        """Revalidate this task's command immediately before its HTTP request."""
        token = self._command_guard.set(validate)
        try:
            yield
        finally:
            self._command_guard.reset(token)

    async def send_command(self, query_string: str) -> WriteResult:
        """Send a write command to the device.

        query_string is a URL-encoded parameter string, e.g.
        'Write=1&StSt=1&PrNm=11&...'
        """
        if not self._write_enabled:
            raise PermissionError("CBDO client in read-only mode")
        if self.use_encryption and self.encryption_key:
            hex_data = _xor_encrypt(query_string, self.encryption_key)
            url = _write_url(self.device_ip, use_encryption=True, data=hex_data)
        else:
            url = _write_url(self.device_ip, use_encryption=False, data=query_string)

        async with self._lock, _LIMITER, asyncio.timeout(5):
            validate = self._command_guard.get()
            if validate is not None:
                validate()
            async with self.session.get(
                url,
                headers={"Connection": "close"},
                allow_redirects=False,
                timeout=DEFAULT_CLIENT_TIMEOUT,
            ) as resp:
                if resp.status != 200:
                    raise CandyCommandHTTPError(resp.status)
                resp_bytes = await _read_limited_response(resp)

            try:
                reply = resp_bytes.decode("utf-8")
            except UnicodeDecodeError:
                raise aiohttp.ClientError("Invalid command response encoding") from None
            return validate_write_response(
                reply,
                self._decode_response_payload,
                require_ack=False,
            )

    @backoff.on_exception(backoff.expo, aiohttp.ClientError, max_tries=3, logger=None)
    @backoff.on_exception(backoff.expo, TimeoutError, max_tries=3, logger=None)
    @backoff.on_exception(backoff.expo, JSONDecodeError, max_tries=3, logger=None)
    async def statistics_with_retry(
        self,
    ) -> WashingMachineStatistics:
        return await self.fetch_statistics()

    async def fetch_statistics(
        self,
    ) -> WashingMachineStatistics:
        resp_json = await self.fetch_raw_statistics()
        _LOGGER.debug("Received appliance statistics response")

        if "statusCounters" not in resp_json:
            if self.strict_legacy_statistics_prepare and resp_json in (
                {"response": "ERROR"},
                {"response": "NO GET"},
            ):
                # Observed on the statistics endpoint during appliance startup.
                # Retry the read within the existing bounded timeout, never a cycle command.
                raise CandyStatisticsNotReady(
                    "Unable to parse statistics response: missing statusCounters key"
                )
            raise ValueError(
                "Unable to parse statistics response: missing statusCounters key"
            )

        _validate_read_response(resp_json, "statusCounters")
        counters = resp_json["statusCounters"]
        if not isinstance(counters, dict) or not any(
            str(counters.get(k)).isdecimal()
            for k in ("Temp0to30", "Temp40", "Temp60to90")
        ):
            raise ValueError("Unusable wash statistics")
        WashingMachineStatistics.validate_counters(counters)
        return WashingMachineStatistics.from_json(counters)


def _status_url(device_ip: str, use_encryption: bool) -> str:
    return f"http://{device_ip}/http-read.json?encrypted={1 if use_encryption else 0}"


def _write_url(device_ip: str, use_encryption: bool, data: str) -> str:
    if use_encryption:
        return f"http://{device_ip}/http-write.json?encrypted=1&data={data}"
    return f"http://{device_ip}/http-write.json?encrypted=0&{data}"


def _statistics_url(device_ip: str, use_encryption: bool) -> str:
    return f"http://{device_ip}/http-getStatistics.json?encrypted={1 if use_encryption else 0}"


def _prepare_statistics_url(device_ip: str, use_encryption: bool) -> str:
    return f"http://{device_ip}/http-prepareStatistics.json?encrypted={1 if use_encryption else 0}"
