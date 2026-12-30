"""One-time simply-Fi catalog retrieval for the verified CBDO model.

Vendor endpoints and PKCE exchange derived from Candy Simply-Fi's MIT-licensed
client/cloud.py. Credentials and tokens are scoped to this setup request.
"""

import asyncio
import base64
import hashlib
import secrets
from typing import Any

import aiohttp
from aiohttp import ClientSession

from ..const import (
    CONF_KEY_DEVICE_MODEL,
    CONF_KEY_DOWNLOADABLE_PROGRAMS,
    CONF_KEY_INTERFACE_TYPE,
    CONF_KEY_PROGRAMS,
)
from ..model_profiles import CBDO485TWME_PROFILE as PROFILE
from . import parse_json_value

_CIAM = "https://api-iot.he.services/ciam"
_API = "https://simply-fi.herokuapp.com/api/v1"
_AGENT = "hOn/3 CFNetwork/1240.0.4 Darwin/20.6.0"
_TIMEOUT = aiohttp.ClientTimeout(total=15, connect=5, sock_read=10)
_MAX_BYTES = 4 * 1024 * 1024


class CloudSetupError(ValueError):
    """Sanitized failure of the optional setup-only cloud exchange."""


def _base64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


async def _request(
    session: aiohttp.ClientSession, method: str, url: str, **kwargs: Any
) -> Any:
    """Bound every reply and prevent credential-bearing redirects."""
    async with session.request(
        method, url, allow_redirects=False, timeout=_TIMEOUT, **kwargs
    ) as response:
        if response.status != 200:
            raise CloudSetupError("Simply-Fi request failed")
        try:
            await response.content.readexactly(_MAX_BYTES + 1)
        except asyncio.IncompleteReadError as exc:
            return parse_json_value(exc.partial.decode("utf-8"))
        raise CloudSetupError("Simply-Fi response exceeds size limit")


def _object(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise CloudSetupError("Unexpected Simply-Fi response")
    return value


def _string(data: dict[str, Any], field: str) -> str:
    value = data.get(field)
    if not isinstance(value, str) or not value.strip():
        raise CloudSetupError("Missing Simply-Fi response field")
    return value


async def _authenticate(
    session: aiohttp.ClientSession, email: str, password: str
) -> dict[str, str]:
    verifier = _base64url(secrets.token_bytes(64))
    challenge = _base64url(hashlib.sha256(verifier.encode("ascii")).digest())
    headers = {"User-Agent": _AGENT}
    # The inherited CIAM API requires GET for authorize. TLS verification remains
    # enabled and redirects are disabled. The URL and response are never logged here.
    authorization = _object(
        await _request(
            session,
            "GET",
            f"{_CIAM}/authorize",
            params={
                "username": email,
                "password": password,
                "code_challenge": challenge,
            },
            headers=headers,
        )
    )
    token_reply = _object(
        await _request(
            session,
            "POST",
            f"{_CIAM}/token",
            json={
                "session_id": _string(authorization, "session_id"),
                "code_verifier": verifier,
            },
            headers=headers,
        )
    )
    tokens = _object(token_reply.get("tokens"))
    identity = _string(tokens, "id_token")
    return {
        "id-token": identity,
        "cognito-token": _string(tokens, "cognito_token"),
        "Authorization": f"Bearer {identity}",
        "Salesforce-Auth": "1",
        "User-Agent": _AGENT,
    }


def _rows(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise CloudSetupError("Unexpected Simply-Fi catalog")
    return [_object(row) for row in value]


def _match_appliance(reply: Any, key: str) -> dict[str, Any]:
    # The local key provides identity even when the vendor's LAN address is stale.
    # No fallback to the only appliance in the account or to an IP alone.
    appliances = [_object(row.get("appliance", row)) for row in _rows(reply)]
    matches = [row for row in appliances if row.get("encryption_key") == key]
    if len(matches) != 1:
        raise CloudSetupError("Simply-Fi appliance identity is missing or ambiguous")
    appliance = matches[0]
    if (
        str(appliance.get("appliance_model", "")).strip().upper() != PROFILE.model
        or str(appliance.get("interface_type", "")).strip().upper()
        != PROFILE.interface_type
        or str(appliance.get("brand") or "Candy").strip().casefold() != "candy"
        or str(
            appliance.get("appliance_type")
            or appliance.get("applianceTypeName")
            or "washer_dryer"
        )
        .strip()
        .casefold()
        != "washer_dryer"
    ):
        raise CloudSetupError("Simply-Fi appliance is outside the CBDO profile")
    return appliance


async def fetch_catalog(email: str, password: str, key: str) -> dict[str, Any]:
    """Download only this washer's catalog and keep account data out of HA storage."""
    try:
        # A separate, short-lived session prevents sharing vendor cookies or
        # authentication state with appliance requests or other integrations.
        async with ClientSession(trust_env=False) as session:
            headers = await _authenticate(session, email, password)
            appliance = _match_appliance(
                await _request(
                    session,
                    "GET",
                    f"{_API}/appliances.json",
                    params={"with_hidden_programs": "1"},
                    headers=headers,
                ),
                key,
            )
            programs = _rows(appliance.get("programs"))
            if not programs:
                raise CloudSetupError("No Simply-Fi programs for the washer")
            reply = await _request(
                session,
                "GET",
                f"{_API}/wm_wd_programs.json",
                params={"interface_type": "Bianca"},
                headers=headers,
            )
            recipes = (
                reply
                if isinstance(reply, list)
                else _object(reply).get("wm_wd_programs")
            )
            return {
                CONF_KEY_DEVICE_MODEL: PROFILE.model,
                CONF_KEY_INTERFACE_TYPE: PROFILE.interface_type,
                CONF_KEY_PROGRAMS: programs,
                CONF_KEY_DOWNLOADABLE_PROGRAMS: [
                    _object(row.get("wm_wd_program", row)) for row in _rows(recipes)
                ],
            }
    except aiohttp.ClientError, TimeoutError, UnicodeError, TypeError, ValueError:
        # Error URLs, response content and exception chains can contain account
        # secrets. Only this fixed message reaches the configuration flow.
        raise CloudSetupError("Could not retrieve the Simply-Fi catalog") from None
