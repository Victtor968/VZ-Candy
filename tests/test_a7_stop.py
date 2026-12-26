"""Stop and statistics share a transport, but each has its own lifecycle."""

import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
from unittest.mock import patch

from homeassistant.exceptions import HomeAssistantError
import pytest
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.vz_candy import const as c

from .test_firmware import machine
from .test_release_guardrails import _press, _status
from .test_remote_button_guards import _writes
from .test_review_findings import _STATUS_URL, _WRITE_URL, _get_state

_STOP = c.UNIQUE_ID_WASH_STOP_BUTTON


def _check_pending(hass, entry, *, command, statistics):
    state = _get_state(hass, "sensor", c.UNIQUE_ID_WASHER_DRYER, entry.entry_id)
    assert state.attributes["command_pending"] is command
    assert state.attributes["statistics_pending"] is statistics
    assert (state.state == "Sending command") is command
    if statistics or command:
        assert not state.attributes["telemetry_confirmed"]
    return state.attributes["telemetry_confirmed"]


def _reads(http):
    return sum(url.path == "/http-read.json" for _, url, *_ in http.mock_calls)


async def _advance(hass, freezer, seconds):
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


@pytest.mark.parametrize("outcome", ["sent", "cancelled", "expired"])
async def test_stop_waits_for_statistics_lock(hass, aioclient_mock, freezer, outcome):
    """Verify simultaneous HA flags, release order, cancellation and revalidation."""
    http = aioclient_mock
    entry, data, coord, stats = await machine(
        hass, http, MachMd="2", PrPh="2", RemTime="30"
    )
    locked, queued, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
    client = coord.client
    send = client.send_command

    async def hold():
        async with client._lock:
            locked.set()
            await release.wait()
            return stats.data

    async def observe(query):
        queued.set()
        return await send(query)

    http.get(_WRITE_URL, text="SUCCESS")
    http.get(_STATUS_URL, json=_status())
    with (
        patch.object(client, "statistics_with_retry", side_effect=hold),
        patch.object(client, "send_command", side_effect=observe),
    ):
        reader = asyncio.create_task(stats.async_request_refresh())
        stop = None
        try:
            await asyncio.wait_for(locked.wait(), timeout=3)
            _check_pending(hass, entry, command=False, statistics=True)
            stop = asyncio.create_task(_press(hass, entry, _STOP))
            await asyncio.wait_for(queued.wait(), timeout=3)
            assert data[c.DATA_KEY_WRITE_PENDING] == 2
            _check_pending(hass, entry, command=True, statistics=True)
            assert (
                _get_state(hass, "button", _STOP, entry.entry_id).state == "unavailable"
            )
            assert not _writes(http)
            if outcome == "cancelled":
                stop.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await stop
                _check_pending(hass, entry, command=False, statistics=True)
                assert data[c.DATA_KEY_WRITE_PENDING] == 1
            if outcome == "expired":
                freezer.tick(timedelta(seconds=360))
        finally:
            release.set()
            await asyncio.wait_for(reader, timeout=3)
            if stop is not None:
                await asyncio.wait_for(
                    asyncio.gather(stop, return_exceptions=True), timeout=3
                )
    assert not client._lock.locked() and data[c.DATA_KEY_WRITE_PENDING] == 0
    assert _check_pending(hass, entry, command=False, statistics=False)
    if outcome == "expired":
        assert isinstance(stop.exception(), HomeAssistantError)
        assert not _writes(http)
    elif outcome == "cancelled":
        await _advance(hass, freezer, 5)
        assert not http.mock_calls
    else:
        await stop
        (write,) = _writes(http)
        assert write[1].query["StSt"] == "0"
        assert coord.data.machine_state.code == 1
        await _advance(hass, freezer, 5)
        assert _reads(http) == 1


@asynccontextmanager
async def _between_attempts(coord, stats):
    """Let the real retry loop release its transport before Stop can write."""
    ready, release = asyncio.Event(), asyncio.Event()
    previous = stats.data

    async def pause(_seconds):
        ready.set()
        await release.wait()

    with (
        patch.object(
            coord.client, "fetch_statistics", side_effect=[TimeoutError(), previous]
        ) as fetch,
        patch("backoff._async.asyncio.sleep", side_effect=pause),
    ):
        reader = asyncio.create_task(stats.async_request_refresh())
        try:
            await asyncio.wait_for(ready.wait(), timeout=3)
            assert coord.statistics_pending and not coord.client._lock.locked()
            yield reader
        finally:
            release.set()
            if not reader.cancelled():
                await asyncio.wait_for(reader, timeout=3)
                assert fetch.await_count == 2 and stats.data is previous


@pytest.mark.parametrize("response", ["SUCCESS", "lost", "ERROR", "empty"])
@pytest.mark.parametrize("next_poll", ["idle", "not_ready"])
async def test_stop_during_backoff_requires_new_telemetry(
    hass, aioclient_mock, freezer, response, next_poll
):
    """A completed statistics exchange cannot confirm the pre-Stop sample."""
    http = aioclient_mock
    entry, data, coord, stats = await machine(
        hass, http, MachMd="2", PrPh="2", RemTime="30"
    )
    previous = coord.last_successful_read
    assert coord.status_fresh
    if response == "lost":
        http.get(_WRITE_URL, exc=TimeoutError())
    else:
        http.get(_WRITE_URL, text="" if response == "empty" else response)
    http.get(
        _STATUS_URL, json=_status() if next_poll == "idle" else {"response": "NO GET"}
    )
    async with _between_attempts(coord, stats):
        if response in ("lost", "ERROR"):
            with pytest.raises(HomeAssistantError):
                await _press(hass, entry, _STOP)
        else:
            await _press(hass, entry, _STOP)
        assert data[c.DATA_KEY_WRITE_PENDING] == 1
        _check_pending(hass, entry, command=False, statistics=True)
        assert _reads(http) == 0
    assert not coord.status_confirmed and not coord.status_fresh
    assert not _check_pending(hass, entry, command=False, statistics=False)
    assert coord.last_successful_read == previous and coord.data.machine_state.code == 2
    assert data[c.DATA_KEY_WRITE_PENDING] == 0
    (write,) = _writes(http)
    assert write[1].query["StSt"] == "0"
    assert _reads(http) == 0
    # One refresh of a running cycle retries NO GET three times at most.
    # The write itself must never be replayed.
    with patch.object(
        coord.client, "status_with_retry", wraps=coord.client.status_with_retry
    ) as refresh:
        await _advance(hass, freezer, 5)
        refresh.assert_awaited_once()
    assert _reads(http) == (1 if next_poll == "idle" else 3)
    assert len(_writes(http)) == 1
    assert _check_pending(hass, entry, command=False, statistics=False) is (
        next_poll == "idle"
    )
    if next_poll == "not_ready":
        assert coord.last_successful_read == previous and not coord.status_fresh
        assert coord.data.machine_state.code == 2
        http.clear_requests()
        http.get(_STATUS_URL, json=_status())
        await coord.async_refresh()
        assert _reads(http) == 1 and not _writes(http)
    assert coord.status_fresh and coord.data.machine_state.code == 1
    assert coord.last_successful_read > previous


@pytest.mark.parametrize("event", ["earlier_read", "unload", "cancel_stats"])
async def test_stop_readback_lifecycle(hass, aioclient_mock, freezer, event):
    """Avoid leaking a timer or duplicating a real read after Stop."""
    http = aioclient_mock
    entry, data, coord, stats = await machine(
        hass, http, MachMd="5", DelVal="2", RemTime="129", DryT="3"
    )
    http.get(_WRITE_URL, text="OK")
    http.get(_STATUS_URL, json=_status())
    async with _between_attempts(coord, stats) as reader:
        await _press(hass, entry, _STOP)
        if event == "cancel_stats":
            reader.cancel()
            with pytest.raises(asyncio.CancelledError):
                await reader
    assert not coord.status_fresh and data[c.DATA_KEY_WRITE_PENDING] == 0
    if event == "earlier_read":
        await coord.async_refresh()
        assert coord.status_fresh and _reads(http) == 1
    if event == "unload":
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
    await _advance(hass, freezer, 5)
    assert len(_writes(http)) == 1
    if event == "unload":
        assert _reads(http) == 0
    else:
        assert coord.status_fresh and _reads(http) == 1
        assert coord.wash_scheduled_start is None


@pytest.mark.parametrize("event", ["new_statistics", "unload_during_retry"])
async def test_readback_across_statistics_lifecycle(
    hass, aioclient_mock, freezer, event
):
    """Retry the read after a new busy window, never after unloading the entry."""
    http = aioclient_mock
    entry, data, coord, stats = await machine(
        hass, http, MachMd="5", DelVal="2", RemTime="129", DryT="3"
    )
    http.get(_WRITE_URL, text="OK")
    http.get(_STATUS_URL, json=_status())
    async with _between_attempts(coord, stats):
        await _press(hass, entry, _STOP)
        if event == "unload_during_retry":
            assert await asyncio.wait_for(
                hass.config_entries.async_unload(entry.entry_id), timeout=3
            )
    assert data[c.DATA_KEY_WRITE_PENDING] == 0
    if event == "new_statistics":
        busy, release = asyncio.Event(), asyncio.Event()

        async def hold():
            busy.set()
            await release.wait()
            return stats.data

        with patch.object(coord.client, "statistics_with_retry", side_effect=hold):
            reader = asyncio.create_task(stats.async_refresh())
            try:
                await asyncio.wait_for(busy.wait(), timeout=3)
                # The second statistics task is intentionally still pending.
                freezer.tick(timedelta(seconds=4))
                async_fire_time_changed(hass)
                await hass.async_block_till_done()
                _check_pending(hass, entry, command=False, statistics=True)
                assert not coord.status_confirmed and _reads(http) == 0
            finally:
                release.set()
                await asyncio.wait_for(reader, timeout=3)
        assert not coord.status_fresh and _reads(http) == 0
    await _advance(hass, freezer, 4)
    assert len(_writes(http)) == 1 and data[c.DATA_KEY_WRITE_PENDING] == 0
    if event == "new_statistics":
        assert _reads(http) == 1 and coord.status_fresh
        assert coord.wash_scheduled_start is None
    else:
        assert _reads(http) == 0 and not coord.status_confirmed
