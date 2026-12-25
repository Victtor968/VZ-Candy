import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.vz_candy.client.model import MachineState
from custom_components.vz_candy.const import (
    DATA_KEY_CLIENT,
    DATA_KEY_COORDINATOR,
    DATA_KEY_WRITE_PENDING,
    DOMAIN,
    UNIQUE_ID_WASH_START_BUTTON,
)

from .test_remote_button_guards import _writes
from .test_review_findings import _CBDO, _WRITE_URL, _get_state
from .test_write_entities_washing_machine import _IDLE_JSON, _init_full_control_custom


@asynccontextmanager
async def _at_limiter(client, operation):
    """Pause only after the actual client has acquired its HTTP lock."""
    waiting = asyncio.Event()
    release = asyncio.Event()

    async def acquire():
        assert client._lock.locked()
        waiting.set()
        await release.wait()

    with patch("custom_components.vz_candy.client._LIMITER") as limiter:
        limiter.__aenter__.side_effect = acquire
        task = asyncio.create_task(operation)
        try:
            await asyncio.wait_for(waiting.wait(), timeout=3)
            assert not task.done()
            yield task
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)


@pytest.mark.parametrize(
    "change",
    [
        "none",
        "limit",
        "expired",
        "remote_off",
        "running",
        "failed",
        "invalidated",
        "statistics",
        "replaced",
        "second_write",
        "detached",
    ],
)
async def test_start_during_deferred_poll(hass, aioclient_mock, freezer, change):
    """A skipped poll is neither a fresh reading nor a failed device request."""
    entry = await _init_full_control_custom(hass, aioclient_mock, _IDLE_JSON, _CBDO)
    data = hass.data[DOMAIN][entry.entry_id]
    coord = data[DATA_KEY_COORDINATOR]
    entity = _get_state(hass, "button", UNIQUE_ID_WASH_START_BUTTON, entry.entry_id)
    assert entity.state != STATE_UNAVAILABLE
    aioclient_mock.get(_WRITE_URL, json={"response": "SUCCESS"})
    read = coord.last_successful_read
    calls = len(aioclient_mock.mock_calls)
    operation = hass.services.async_call(
        "button", "press", {"entity_id": entity.entity_id}, blocking=True
    )
    async with _at_limiter(data[DATA_KEY_CLIENT], operation) as task:
        assert data[DATA_KEY_WRITE_PENDING] == 1
        await coord.async_refresh()
        await coord.async_refresh()
        assert len(aioclient_mock.mock_calls) == calls
        assert coord.last_successful_read == read
        assert not coord.status_confirmed and not coord.status_fresh
        assert hass.states.get(entity.entity_id).state == STATE_UNAVAILABLE
        if change == "limit":
            freezer.tick(timedelta(seconds=90))
        elif change == "expired":
            freezer.tick(timedelta(seconds=90, milliseconds=1))
        elif change == "remote_off":
            coord.data.remote_control = False
        elif change == "running":
            coord.data.machine_state = MachineState.RUNNING
        elif change == "failed":
            coord.last_update_success = False
        elif change == "invalidated":
            coord.status_confirmed = False
            await coord.async_refresh()
        elif change == "statistics":
            coord.statistics_pending = True
        elif change == "replaced":
            coord.data = replace(coord.data)
        elif change == "detached":
            data[DATA_KEY_COORDINATOR] = object()
        elif change == "second_write":
            data[DATA_KEY_WRITE_PENDING] += 1
        assert not _writes(aioclient_mock)

    if change == "second_write":
        data[DATA_KEY_WRITE_PENDING] -= 1
    data[DATA_KEY_COORDINATOR] = coord
    assert data[DATA_KEY_WRITE_PENDING] == 0
    if change in {"none", "limit"}:
        await task
        (write,) = _writes(aioclient_mock)
        assert write[1].query["StSt"] == "1"
    else:
        with pytest.raises(HomeAssistantError, match="command is unavailable"):
            await task
        assert not _writes(aioclient_mock)
