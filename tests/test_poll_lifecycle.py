"""Exercise liveness, telemetry gaps and cleanup through Home Assistant."""

import asyncio
from dataclasses import replace
from datetime import timedelta
import logging
from unittest.mock import AsyncMock, patch

from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
import pytest

import custom_components.vz_candy as vz
from custom_components.vz_candy import const as c
from custom_components.vz_candy.client import CandyStatusNotReady
from custom_components.vz_candy.client.model import MachineState
from custom_components.vz_candy.schedule import remember_start, restore_start

from .test_firmware import machine
from .test_remote_button_guards import _writes
from .test_review_findings import _WRITE_URL, _get_state


async def test_deferred_read_after_no_get_expiry(hass, aioclient_mock, freezer):
    """A pending command must not renew an expired snapshot or poll the washer."""
    entry, data, coord, _ = await machine(hass, aioclient_mock)
    original = coord.last_successful_read
    freezer.tick(timedelta(seconds=360))
    with patch.object(
        coord.client, "status", side_effect=CandyStatusNotReady("NO GET")
    ):
        await coord.async_refresh()
    assert not coord.last_update_success and not coord.status_fresh
    data[c.DATA_KEY_WRITE_PENDING] = 1
    try:
        with (
            patch.object(coord.client, "status") as direct,
            patch.object(coord.client, "status_with_retry") as retry,
        ):
            await coord.async_refresh()
            assert not coord.last_update_success and not coord.status_fresh
            assert coord.last_successful_read == original
            assert (
                _get_state(
                    hass, "button", c.UNIQUE_ID_WASH_START_BUTTON, entry.entry_id
                ).state
                == "unavailable"
            )
            direct.assert_not_awaited()
            retry.assert_not_awaited()
    finally:
        data[c.DATA_KEY_WRITE_PENDING] = 0
    assert not _writes(aioclient_mock)


async def test_cancel_statistics_releases_gate(hass, aioclient_mock):
    """Cancellation must release counters without reauthorizing a deferred snapshot."""
    _, data, coord, stats = await machine(hass, aioclient_mock)
    old = stats.data
    assert old is not None
    started = asyncio.Event()

    async def hold():
        started.set()
        await asyncio.Event().wait()

    with patch.object(coord.client, "statistics_with_retry", side_effect=hold):
        task = asyncio.create_task(stats.async_request_refresh())
        try:
            await asyncio.wait_for(started.wait(), timeout=3)
            assert coord.statistics_pending and not coord.status_fresh
            assert data[c.DATA_KEY_WRITE_PENDING] == 1
            await coord.async_refresh()
            assert not coord.status_confirmed
        finally:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
    assert data[c.DATA_KEY_WRITE_PENDING] == 0
    assert not coord.statistics_pending and not coord.status_fresh
    assert stats.data is old
    assert not _writes(aioclient_mock)


async def test_cancel_stop_queued_behind_statistics(hass, aioclient_mock):
    """The statistics request still owns the queue after a waiting Stop is cancelled."""
    entry, data, coord, stats = await machine(
        hass, aioclient_mock, MachMd="2", PrPh="2", RemTime="30"
    )
    client = coord.client
    blocked, queued, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
    send = client.send_command

    async def hold_statistics():
        async with client._lock:
            blocked.set()
            await release.wait()
            return stats.data

    async def observe_stop(query):
        queued.set()
        return await send(query)

    stop = _get_state(hass, "button", c.UNIQUE_ID_WASH_STOP_BUTTON, entry.entry_id)
    with (
        patch.object(client, "statistics_with_retry", side_effect=hold_statistics),
        patch.object(client, "send_command", side_effect=observe_stop),
        patch.object(
            coord, "async_request_refresh", wraps=coord.async_request_refresh
        ) as refresh,
    ):
        reader = asyncio.create_task(stats.async_request_refresh())
        command = None
        try:
            await asyncio.wait_for(blocked.wait(), timeout=3)
            command = asyncio.create_task(
                hass.services.async_call(
                    "button", "press", {"entity_id": stop.entity_id}, blocking=True
                )
            )
            await asyncio.wait_for(queued.wait(), timeout=3)
            assert data[c.DATA_KEY_WRITE_PENDING] == 2 and client._lock.locked()
            command.cancel()
            with pytest.raises(asyncio.CancelledError):
                await command
            assert data[c.DATA_KEY_WRITE_PENDING] == 1 and coord.statistics_pending
            refresh.assert_not_awaited()
        finally:
            if command is not None and not command.done():
                command.cancel()
                await asyncio.gather(command, return_exceptions=True)
            release.set()
            await asyncio.wait_for(reader, timeout=3)
    assert not coord.statistics_pending and data[c.DATA_KEY_WRITE_PENDING] == 0
    assert not client._lock.locked() and not aioclient_mock.mock_calls


async def test_failed_unload_keeps_schedule_and_callbacks(hass, aioclient_mock):
    entry, data, coord, _ = await machine(
        hass, aioclient_mock, MachMd="5", DelVal="2", RemTime="129", DryT="3"
    )
    start = coord.wash_scheduled_start
    assert start is not None
    callbacks = (
        data[c.DATA_KEY_STATS_REFRESH_UNSUB],
        data[c.DATA_KEY_WASH_ERROR_UNSUB],
    )
    with patch.object(
        hass.config_entries, "async_unload_platforms", return_value=False
    ):
        assert not await vz.async_unload_entry(hass, entry)
    assert entry.entry_id in hass.data.get(c.DOMAIN, {})
    assert hass.data[c.DOMAIN][entry.entry_id] is data
    assert coord.wash_scheduled_start == start
    assert (
        data[c.DATA_KEY_STATS_REFRESH_UNSUB],
        data[c.DATA_KEY_WASH_ERROR_UNSUB],
    ) == callbacks
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.entry_id not in hass.data.get(c.DOMAIN, {})
    assert not _writes(aioclient_mock)


async def test_reload_anchors_retained_once_until_expiry(hass, aioclient_mock, freezer):
    _, _, coord, _ = await machine(
        hass, aioclient_mock, MachMd="5", DelVal="2", RemTime="129", DryT="3"
    )
    start = coord.wash_scheduled_start
    assert start is not None
    remember_start(hass, "one", coord)
    freezer.tick(timedelta(seconds=10))
    second = start + timedelta(seconds=10)
    coord.wash_scheduled_start = second
    remember_start(hass, "two", coord)
    freezer.tick(timedelta(seconds=19))
    restore_start(hass, "one", coord)
    assert coord.wash_scheduled_start == start
    coord.wash_scheduled_start = second
    restore_start(hass, "one", coord)
    assert coord.wash_scheduled_start == second
    freezer.tick(timedelta(seconds=1))
    restore_start(hass, "two", coord)
    assert coord.wash_scheduled_start == second
    assert not _writes(aioclient_mock)


async def test_missing_delay_keeps_anchor_only_for_identical_cycle(
    hass, aioclient_mock, freezer
):
    _, _, coord, _ = await machine(
        hass, aioclient_mock, MachMd="5", DelVal="2", RemTime="129", DryT="3"
    )
    anchor = coord.wash_scheduled_start
    assert anchor is not None
    freezer.tick(timedelta(minutes=1))
    missing = replace(coord.data, delay_value=None)
    with patch.object(
        coord.client,
        "status_with_retry",
        side_effect=[missing, replace(missing, temp=30)],
    ):
        await coord.async_refresh()
        assert coord.status_fresh and coord.wash_scheduled_start == anchor
        await coord.async_refresh()
        assert coord.status_fresh and coord.wash_scheduled_start is None
    assert not _writes(aioclient_mock)


async def test_listeners_survive_missing_samples_and_ignore_initial_clear(
    hass, aioclient_mock
):
    """A gap cannot clear a fault or consume the next end-of-cycle transition."""
    entry, _, live, _ = await machine(hass, aioclient_mock)
    coord = DataUpdateCoordinator(
        hass, logging.getLogger(__name__), name="observed", config_entry=entry
    )
    stats = DataUpdateCoordinator(
        hass, logging.getLogger(__name__), name="counters", config_entry=entry
    )
    reading = replace(live.data, machine_state=MachineState.RUNNING, error=0)
    with (
        patch.object(vz, "pn_async_create") as create,
        patch.object(vz, "pn_async_dismiss") as dismiss,
        patch.object(stats, "async_request_refresh", new_callable=AsyncMock) as fetch,
    ):
        remove_error = vz._register_wash_error_listener(hass, entry, coord)
        remove_stats = vz._register_stats_refresh_listener(hass, entry, coord, stats)
        try:
            coord.async_set_updated_data(reading)
            dismiss.assert_not_called()
            coord.async_set_updated_data(replace(reading, error=2))
            create.assert_called_once()
            coord.async_set_updated_data(None)
            coord.async_set_updated_data(replace(reading, error=None))
            dismiss.assert_not_called()
            fetch.assert_not_awaited()
            coord.async_set_updated_data(
                replace(reading, machine_state=MachineState.FINISHED1)
            )
            await hass.async_block_till_done()
            dismiss.assert_called_once_with(
                hass, c.NOTIF_ID_WASH_ERROR.format(entry.entry_id)
            )
            fetch.assert_awaited_once()
        finally:
            remove_error()
            remove_stats()
    assert not _writes(aioclient_mock)


async def test_stop_during_statistics_retry_waits_to_poll(hass, aioclient_mock):
    """Stop can complete between read attempts but may not steal the last pending slot."""
    entry, data, coord, stats = await machine(
        hass, aioclient_mock, MachMd="2", PrPh="2", RemTime="30"
    )
    stop = _get_state(hass, "button", c.UNIQUE_ID_WASH_STOP_BUTTON, entry.entry_id)
    aioclient_mock.get(_WRITE_URL, json={"response": "SUCCESS"})
    retry, resume = asyncio.Event(), asyncio.Event()
    previous = stats.data
    assert previous is not None

    async def hold_backoff(_seconds):
        retry.set()
        await resume.wait()

    with (
        patch.object(
            coord.client, "fetch_statistics", side_effect=[TimeoutError(), previous]
        ) as fetch,
        patch("backoff._async.asyncio.sleep", side_effect=hold_backoff),
        patch.object(
            coord, "async_request_refresh", wraps=coord.async_request_refresh
        ) as refresh,
    ):
        reader = asyncio.create_task(stats.async_request_refresh())
        try:
            await asyncio.wait_for(retry.wait(), timeout=3)
            assert coord.statistics_pending and not coord.client._lock.locked()
            await hass.services.async_call(
                "button", "press", {"entity_id": stop.entity_id}, blocking=True
            )
            assert data[c.DATA_KEY_WRITE_PENDING] == 1 and coord.statistics_pending
            refresh.assert_not_awaited()
            (write,) = _writes(aioclient_mock)
            assert dict(write[1].query) == {
                "encrypted": "0",
                "Write": "1",
                "StSt": "0",
                "DelMd": "0",
                "PrNm": "1",
            }
        finally:
            resume.set()
            await asyncio.wait_for(reader, timeout=3)
    assert fetch.await_count == 2 and stats.data is previous
    assert not coord.statistics_pending and data[c.DATA_KEY_WRITE_PENDING] == 0
    assert len(aioclient_mock.mock_calls) == 1
