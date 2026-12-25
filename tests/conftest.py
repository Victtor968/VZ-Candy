"""Shared fixtures for the Candy integration."""

from __future__ import annotations

import asyncio
from collections.abc import Generator
from importlib import import_module
from importlib.util import find_spec
import sys
from typing import Any
from unittest.mock import AsyncMock, patch

from aiolimiter import AsyncLimiter
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest

# The fixture provider for HA 2025.10 exports the same helpers under its old name.
if find_spec("pytest_homeassistant") is None:
    for suffix in ("", ".common", ".test_util", ".test_util.aiohttp"):
        sys.modules[f"pytest_homeassistant{suffix}"] = import_module(
            f"pytest_homeassistant_custom_component{suffix}"
        )


@pytest.fixture
def hass(hass: HomeAssistant) -> HomeAssistant:
    """Use the supported device/entity ID format expected by existing tests."""
    if hasattr(er, "EntityNamePart"):
        er.async_get(hass).async_update_settings(
            entity_id_parts=[er.EntityNamePart.DEVICE, er.EntityNamePart.ENTITY]
        )
    return hass


# This fixture enables loading custom integrations in all tests.
# Remove to enable selective use of this fixture
@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(
    enable_custom_integrations: Any,
) -> None:
    """Enable custom integrations."""


# This fixture is used to prevent HomeAssistant from attempting to create and dismiss persistent
# notifications. These calls would fail without this fixture since the persistent_notification
# integration is never loaded during a test.


@pytest.fixture(name="disable_api_rate_limiter", autouse=True)
def disable_api_rate_limiter() -> Generator[AsyncLimiter]:
    """Disable API rate limiter for tests."""
    with patch("custom_components.vz_candy.client._LIMITER"):
        yield AsyncLimiter(max_rate=1000, time_period=1)


@pytest.fixture(name="fast_button_sleep", autouse=True)
def fast_button_sleep() -> Generator[None]:
    """Mock button settling delay so tests run quickly."""
    with patch(
        "custom_components.vz_candy.remote_button.command_settling_delay",
        return_value=0,
    ):
        yield


@pytest.fixture(name="fast_client_statistics_delay", autouse=True)
def fast_client_statistics_delay() -> Generator[None]:
    """Mock statistics preparation settling delay so tests run quickly."""
    with patch("custom_components.vz_candy.client.STATISTICS_PREPARATION_DELAY", 0.0):
        yield


@pytest.fixture(autouse=True)
def retry_clock():
    """Skip only backoff waits so frozen monotonic time cannot block the event loop."""

    with patch("backoff._async.asyncio", wraps=asyncio) as mod:
        mod.sleep = AsyncMock()
        yield
