"""Compare the actual HA timestamp through reload using synthetic CBDO status."""

from datetime import UTC, datetime, timedelta
import json

import pytest

from custom_components.vz_candy.const import (
    DATA_KEY_COORDINATOR,
    DOMAIN,
    UNIQUE_ID_WASH_SCHEDULED_START,
)
from custom_components.vz_candy.schedule import remember_start, restore_start

from .test_remote_button_guards import _writes
from .test_review_findings import _CBDO, _STATUS_URL, _get_state
from .test_write_entities_washing_machine import _IDLE_JSON, _init_full_control_custom


@pytest.mark.parametrize(
    "change", ["none", "cancel", "different_dry", "different_delay", "expired", "stale"]
)
async def test_scheduled_start_reload(hass, aioclient_mock, freezer, change):
    """Reuse only a recent matching program, and only after a live reading."""
    freezer.move_to("2026-12-23T10:46:00+00:00")
    payload = json.loads(_IDLE_JSON)
    status = payload["statusLavatrice"]
    status.update(MachMd="5", DelVal="2", RemTime="129", DryT="3")
    entry = await _init_full_control_custom(
        hass, aioclient_mock, json.dumps(payload), _CBDO
    )
    before = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
    first = before.wash_scheduled_start
    assert first == datetime.now(UTC) + timedelta(hours=2)
    freezer.tick(timedelta(minutes=20))
    if change != "stale":
        await before.async_refresh()
        assert before.status_fresh
    else:
        assert not before.status_fresh
    assert before.wash_scheduled_start == first
    if change == "cancel":
        status.update(MachMd="1", DelVal="255", DryT="0", RemTime="0")
    elif change == "different_dry":
        status.update(DryT="2", RemTime="199")
    elif change == "different_delay":
        status.update(DelVal="3")
    aioclient_mock.clear_requests()
    aioclient_mock.get(_STATUS_URL, json=payload)
    if change == "expired":
        assert await hass.config_entries.async_unload(entry.entry_id)
        freezer.tick(timedelta(seconds=31))
        assert await hass.config_entries.async_setup(entry.entry_id)
    else:
        assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    after = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
    assert after is not before and after.status_fresh
    assert after.last_successful_read == datetime.now(UTC)
    expected = (
        first
        if change == "none"
        else datetime.now(UTC) + timedelta(hours=int(status["DelVal"]))
    )
    if change == "cancel":
        assert after.wash_scheduled_start is None
        assert after.data.delay_value == 0
    else:
        assert after.wash_scheduled_start == expected
        state = _get_state(
            hass, "sensor", UNIQUE_ID_WASH_SCHEDULED_START, entry.entry_id
        )
        assert datetime.fromisoformat(state.state) == expected
    assert not _writes(aioclient_mock)


async def test_reload_does_not_transfer_another_entry_or_an_expired_time(
    hass, aioclient_mock, freezer
):
    """Use only the in-memory times belonging to this specific config entry."""
    payload = json.loads(_IDLE_JSON)
    payload["statusLavatrice"].update(MachMd="5", DelVal="2", RemTime="129", DryT="3")
    entry = await _init_full_control_custom(
        hass, aioclient_mock, json.dumps(payload), _CBDO
    )
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
    previous = coordinator.wash_scheduled_start
    assert previous is not None
    remember_start(hass, "first", coordinator)
    freezer.tick(timedelta(seconds=10))
    coordinator.wash_scheduled_start = previous + timedelta(seconds=10)
    restore_start(hass, "second", coordinator)
    assert coordinator.wash_scheduled_start == previous + timedelta(seconds=10)
    freezer.tick(timedelta(seconds=21))
    remember_start(hass, "second", coordinator)
    coordinator.wash_scheduled_start = previous + timedelta(seconds=31)
    restore_start(hass, "first", coordinator)
    assert coordinator.wash_scheduled_start == previous + timedelta(seconds=31)
    restore_start(hass, "second", coordinator)
    assert coordinator.wash_scheduled_start == previous + timedelta(seconds=10)
    assert not _writes(aioclient_mock)
