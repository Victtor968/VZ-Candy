"""Defensive Home Assistant platform contracts for missing or incomplete readings."""

from datetime import timedelta
import json
from unittest.mock import Mock, patch

from homeassistant.components.sensor import SensorExtraStoredData
from homeassistant.core import State
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    mock_restore_cache_with_extra_data,
)

from custom_components.vz_candy import binary_sensor, const as c, number, sensor

from .common import TEST_IP
from .test_firmware import machine
from .test_remote_button_guards import _writes
from .test_review_findings import _STATUS_URL, _get_state
from .test_write_entities_washing_machine import _IDLE_JSON, _add_stats_mocks


async def test_platforms_wait_for_washer_status(hass, aioclient_mock):
    """The platform entry points must not register phantom entities before data."""
    entry, _, coord, _ = await machine(hass, aioclient_mock)
    for platform, expected in (
        (binary_sensor, binary_sensor.CandyWashRemoteControlBinarySensor),
        (number, number.WashDelayNumber),
        (sensor, sensor.CandyWashingMachineSensor),
    ):
        add = Mock()
        with patch.object(coord, "data", None):
            await platform.async_setup_entry(hass, entry, add)
        add.assert_not_called()
        await platform.async_setup_entry(hass, entry, add)
        add.assert_called_once()
        assert sum(isinstance(e, expected) for e in add.call_args.args[0]) == 1
    assert not aioclient_mock.mock_calls


async def test_counter_entities_require_a_statistics_coordinator(hass, aioclient_mock):
    entry, data, _, _ = await machine(hass, aioclient_mock)
    counters = {
        sensor.CandyWashTotalCyclesSensor,
        sensor.CandyWashTotalDryingCyclesSensor,
    }
    without = []
    with patch.dict(data):
        del data[c.DATA_KEY_STATS_COORDINATOR]
        await sensor.async_setup_entry(hass, entry, without.extend)
    assert not counters.intersection(map(type, without))
    assert any(
        isinstance(entity, sensor.CandyWashRemainingTimeSensor) for entity in without
    )
    complete = []
    await sensor.async_setup_entry(hass, entry, complete.extend)
    assert set(map(type, complete)) == set(map(type, without)) | counters
    assert len(complete) == len(without) + 2
    assert not aioclient_mock.mock_calls


@pytest.mark.parametrize(("stored", "expected"), [(255, "255"), ("255", "unknown")])
async def test_restore_error_requires_numeric_sensor_metadata(
    hass, aioclient_mock, stored, expected
):
    """Never turn a missing error into a cleared fault or a text cache into a number."""
    entry = MockConfigEntry(
        domain=c.DOMAIN,
        data={
            c.CONF_KEY_DEVICE_MODEL: "CBDO485TWME/1-S",
            c.CONF_KEY_INTERFACE_TYPE: "3D_DUAL",
            c.CONF_KEY_USE_ENCRYPTION: False,
            "ip_address": TEST_IP,
        },
    )
    entry.add_to_hass(hass)
    entity = er.async_get(hass).async_get_or_create(
        "sensor",
        c.DOMAIN,
        c.UNIQUE_ID_WASH_ERROR.format(entry.entry_id),
        config_entry=entry,
    )
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State(entity.entity_id, "255"),
                SensorExtraStoredData(
                    native_value=stored, native_unit_of_measurement=None
                ).as_dict(),
            )
        ],
    )
    payload = json.loads(_IDLE_JSON)
    del payload["statusLavatrice"]["Err"]
    aioclient_mock.get(_STATUS_URL, json=payload)
    _add_stats_mocks(aioclient_mock)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get(entity.entity_id)
    assert state.state == expected
    assert ("firmware_code_interpretation" in state.attributes) == (expected == "255")
    coord = hass.data[c.DOMAIN][entry.entry_id][c.DATA_KEY_COORDINATOR]
    aioclient_mock.clear_requests()
    aioclient_mock.get(_STATUS_URL, text=_IDLE_JSON)
    await coord.async_refresh()
    cleared = hass.states.get(entity.entity_id)
    assert (
        cleared.state == "0"
        and "firmware_code_interpretation" not in cleared.attributes
    )
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize("minutes", ["0", "-1", "0.0"])
async def test_no_finish_without_positive_duration(
    hass, aioclient_mock, minutes, freezer
):
    entry, _, _, _ = await machine(hass, aioclient_mock)
    duration = _get_state(
        hass, "sensor", c.UNIQUE_ID_WASH_ESTIMATED_DURATION, entry.entry_id
    )
    finish = _get_state(
        hass, "sensor", c.UNIQUE_ID_WASH_SCHEDULED_FINISH, entry.entry_id
    )
    # A restored or replaced sensor can publish a numeric zero before its first estimate.
    hass.states.async_set(duration.entity_id, minutes)
    await hass.async_block_till_done()
    assert hass.states.get(finish.entity_id).state == "unavailable"
    hass.states.async_set(duration.entity_id, "49")
    await hass.async_block_till_done()
    observed = dt_util.parse_datetime(hass.states.get(finish.entity_id).state)
    assert observed == (dt_util.utcnow() + timedelta(minutes=49)).replace(microsecond=0)
    assert not aioclient_mock.mock_calls


@pytest.mark.parametrize(("dry_code", "minutes"), [("4", 90), ("9", 90), ("6", 180)])
async def test_firmware_duration_fallback_without_drying_selector(
    hass, aioclient_mock, dry_code, minutes
):
    entry, _, _, _ = await machine(hass, aioclient_mock, DryT=dry_code)
    dry = _get_state(hass, "select", c.UNIQUE_ID_WASH_DRY_SELECT, entry.entry_id)
    duration = _get_state(
        hass, "sensor", c.UNIQUE_ID_WASH_ESTIMATED_DURATION, entry.entry_id
    )
    hass.states.async_set(dry.entity_id, "unavailable", force_update=True)
    await hass.async_block_till_done()
    assert hass.states.get(duration.entity_id).state == str(minutes)
    assert not aioclient_mock.mock_calls


async def test_error_without_live_sample_prefers_the_last_numeric_restore(
    hass, aioclient_mock
):
    entry, _, coord, _ = await machine(hass, aioclient_mock, Err="0")
    error = sensor.CandyWashErrorSensor(coord, entry)
    error.hass = hass
    error.entity_id = _get_state(
        hass, "sensor", c.UNIQUE_ID_WASH_ERROR, entry.entry_id
    ).entity_id
    stored = SensorExtraStoredData(native_value=255, native_unit_of_measurement=None)
    with patch.object(error, "async_get_last_sensor_data", return_value=stored):
        await error.async_added_to_hass()
    try:
        assert error.native_value == 0
        with patch.object(coord, "data", None):
            assert error.native_value == 255 and error.available
            assert error.extra_state_attributes == {
                "firmware_code_interpretation": "unknown"
            }
    finally:
        await error.async_will_remove_from_hass()
    assert not aioclient_mock.mock_calls
