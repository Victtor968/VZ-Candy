"""Recover the CBDO transport key from its local read-only status endpoint.

Uses the 16-byte XOR known-plaintext technique from Candy Simply-Fi
(client/decryption.py, MIT). Only the washer status signature is needed here.
"""

import asyncio

import aiohttp

from .. import client
from . import (
    DEFAULT_CLIENT_TIMEOUT,
    _parse_json_safe,
    _read_limited_response,
    _status_url,
    _validate_read_response,
)
from .codec import decrypt

# The top-level washer register name is stable even when spacing changes.
_SIGNATURE = b'"statusLavatrice"'[:16]
_KEY_LENGTH = 16
# The signature is at the start of ordinary washer status documents. Limit
# the search for malformed responses so setup cannot monopolize an executor.
_HEADER_LIMIT = 256


def find_washer_key(ciphertext: bytes) -> str:
    """Return a unique printable key that decodes an actual washer JSON object."""
    candidates: set[str] = set()
    for offset in range(min(_HEADER_LIMIT, len(ciphertext) - _KEY_LENGTH + 1)):
        window = bytes(
            a ^ b
            for a, b in zip(
                ciphertext[offset : offset + _KEY_LENGTH], _SIGNATURE, strict=True
            )
        )
        rotation = offset % _KEY_LENGTH
        key = window[-rotation:] + window[:-rotation] if rotation else window
        if not (key.isascii() and all(32 <= value <= 126 for value in key)):
            continue
        try:
            payload = _parse_json_safe(decrypt(key, ciphertext))
            _validate_read_response(payload, "statusLavatrice")
        except UnicodeError, ValueError, TypeError:
            continue
        if isinstance(payload.get("statusLavatrice"), dict):
            candidates.add(key.decode("ascii"))
    if len(candidates) != 1:
        raise ValueError("Could not recover a unique washer key")
    return candidates.pop()


async def recover_washer_key(session: aiohttp.ClientSession, address: str) -> str:
    """Read only status, without redirects or any state-changing request."""
    async with (
        client._LIMITER,
        session.get(
            _status_url(address, use_encryption=True),
            headers={"Connection": "close"},
            allow_redirects=False,
            timeout=DEFAULT_CLIENT_TIMEOUT,
        ) as response,
    ):
        if response.status != 200:
            raise ValueError("Washer key recovery read failed")
        raw = await _read_limited_response(response)
    ciphertext = bytes.fromhex(raw.decode("ascii").strip().strip("\x00").strip())
    return await asyncio.to_thread(find_washer_key, ciphertext)
