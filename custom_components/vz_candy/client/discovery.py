"""Bounded, read-only discovery of washer candidates on connected private LANs.

The original Candy Simply-Fi discovery uses the local http-read.json endpoint.
This variant uses HA's configured IPv4 adapters and validates washer telemetry.
"""

import asyncio
from ipaddress import IPv4Address, IPv4Network

import aiohttp
from homeassistant.components.network import async_get_adapters
from homeassistant.components.network.models import Adapter
from homeassistant.core import HomeAssistant

from ..model_profiles import CBDO485TWME_PROFILE as PROFILE
from ..provisioning import _RANGES, validate_local_address
from . import (
    _parse_json_safe,
    _read_limited_response,
    _status_url,
    _validate_read_response,
)
from .codec import decrypt
from .key_recovery import find_washer_key
from .model import WashingMachineStatus

_MAX_ADDRESSES = 508
_MAX_CONCURRENT = 32
_MAX_DISCOVERY_RESPONSE = 16 * 1024
# The CBDO real LAN reply took more than one second while idle. Keep a
# short connection timeout for absent hosts and give responding devices time
# to return their telemetry.
_PROBE_TIMEOUT = aiohttp.ClientTimeout(total=4, connect=1, sock_read=3.5)
_DISCOVERY_TIMEOUT = 30


def candidate_addresses(adapters: list[Adapter]) -> list[str]:
    """Use enabled private adapters, respecting their prefix and limiting large LANs."""
    enabled = sorted(
        (adapter for adapter in adapters if adapter["enabled"]),
        key=lambda adapter: not adapter["default"],
    )
    own = {item["address"] for adapter in adapters for item in adapter["ipv4"]}
    seen = set(own)
    addresses: list[str] = []
    for adapter in enabled:
        for item in adapter["ipv4"]:
            ip = IPv4Address(item["address"])
            if not any(ip in block for block in _RANGES):
                continue
            # Retain smaller actual networks; scan only the local /24 slice of
            # larger allocations. Never expand a /28 (for example) to a /24.
            network = IPv4Network(
                f"{ip}/{max(24, item['network_prefix'])}", strict=False
            )
            for host in network.hosts():
                address = str(host)
                if address in seen:
                    continue
                seen.add(address)
                addresses.append(address)
                if len(addresses) == _MAX_ADDRESSES:
                    return addresses
    return addresses


def _washer_candidate(raw: bytes) -> bool:
    """Recognize valid washer status, without inferring the exact model from it."""
    text = raw.decode("utf-8").strip().strip("\x00").strip()
    if text.startswith("{"):
        payload = _parse_json_safe(text)
    else:
        encrypted = bytes.fromhex(text)
        key = find_washer_key(encrypted)
        payload = _parse_json_safe(decrypt(key.encode("ascii"), encrypted))
    if "statusLavatrice" not in payload or any(
        name in payload
        for name in ("statusTD", "statusDWash", "statusForno", "statusWCool")
    ):
        return False
    _validate_read_response(payload, "statusLavatrice")
    status = WashingMachineStatus.from_json(
        payload["statusLavatrice"],
        remaining_time_in_minutes=PROFILE.remaining_time_in_minutes,
        delay_in_hours=PROFILE.delay_in_hours,
        idle_delay_sentinel=PROFILE.idle_delay_sentinel,
    )
    return status.unrecognized_phase is None


async def _probe(
    hass: HomeAssistant,
    session: aiohttp.ClientSession,
    address: str,
    limiter: asyncio.Semaphore,
) -> str | None:
    """Make at most one read-only request to a candidate address."""
    try:
        async with limiter:
            validate_local_address(hass, address)
            async with session.get(
                _status_url(address, use_encryption=True),
                headers={"Connection": "close"},
                allow_redirects=False,
                timeout=_PROBE_TIMEOUT,
            ) as response:
                if response.status != 200:
                    return None
                raw = await _read_limited_response(response)
            if len(raw) > _MAX_DISCOVERY_RESPONSE:
                return None
            if await asyncio.to_thread(_washer_candidate, raw):
                return address
    except (
        aiohttp.ClientError,
        TimeoutError,
        UnicodeError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
    ):
        # Unrelated LAN services, offline appliances and malformed telemetry
        # are ordinary discovery misses. Never log the responses or keys.
        pass
    return None


async def discover_washers(
    hass: HomeAssistant, session: aiohttp.ClientSession
) -> tuple[str, ...]:
    """Return candidates in deterministic adapter/address order within a time limit."""
    addresses: list[str] = []
    found: set[str] = set()
    limiter = asyncio.Semaphore(_MAX_CONCURRENT)

    async def probe_one(address: str) -> None:
        if await _probe(hass, session, address, limiter) is not None:
            found.add(address)

    try:
        async with asyncio.timeout(_DISCOVERY_TIMEOUT):
            addresses = candidate_addresses(await async_get_adapters(hass))
            await asyncio.gather(*(probe_one(address) for address in addresses))
    except TimeoutError:
        # Gathering cancels outstanding requests at the deadline. Keep the
        # appliances already confirmed instead of discarding the entire scan.
        if not addresses:
            raise
    return tuple(address for address in addresses if address in found)
