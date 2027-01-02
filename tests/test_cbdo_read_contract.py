"""CBDO-only contracts for interrupted status reads and restored schedules."""

from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
import json
from unittest.mock import patch

from custom_components.vz_candy import const as c, sensor
from custom_components.vz_candy.client import CandyStatusNotReady
from custom_components.vz_candy.client.model import WashProgramState

from .test_firmware import machine
from .test_review_findings import _CBDO, _STATUS_URL, _get_state
from .test_write_entities_washing_machine import (
    _COTTON,
    _IDLE_JSON,
    _init_full_control_custom,
)


async def test_schedule_sensors_follow_telemetry_loss_and_return(hass, aioclient_mock):
    """Retained selectors cannot stand in for the firmware's confirmed schedule."""
    entry, _, coord, _ = await machine(
        hass, aioclient_mock, MachMd="5", DelVal="2", RemTime="129", DryT="3"
    )
    entities = []
    await sensor.async_setup_entry(hass, entry, entities.extend)
    by_type = {type(entity): entity for entity in entities}
    start = coord.wash_scheduled_start
    assert start == coord.last_successful_read + timedelta(hours=2)
    checks = (
        (sensor.CandyWashEstimatedDurationSensor, 129),
        (sensor.CandyWashScheduledStartSensor, start),
        (sensor.CandyWashScheduledFinishSensor, start + timedelta(minutes=129)),
    )
    for kind, expected in checks:
        entity = by_type[kind]
        entity.hass = hass
        assert entity.available and entity.native_value == expected
        with patch.object(coord, "data", None):
            assert not entity.available
            assert entity.native_value is None
        assert entity.available and entity.native_value == expected
    assert not aioclient_mock.mock_calls


async def test_missing_decoded_read_does_not_confirm_or_rearm(
    hass, aioclient_mock, freezer
):
    """A broken decoder contract must fail closed even after a good reading."""
    _, _, coord, _ = await machine(hass, aioclient_mock)
    original, first = coord.data, coord.last_successful_read
    assert coord.status_fresh
    coord.start_interlock.pending = True
    freezer.tick(timedelta(seconds=35))
    with patch.object(coord.client, "status", side_effect=[None, original]) as fetch:
        await coord.async_refresh()
        assert not coord.last_update_success
        assert not coord.status_confirmed and not coord.status_fresh
        assert coord.last_successful_read == first and coord.status_age == 35
        assert coord.data is original and coord.start_interlock.pending
        await coord.async_refresh()
        assert fetch.await_count == 2
    assert coord.last_update_success and coord.status_fresh and coord.status_age == 0
    assert coord.last_successful_read == first + timedelta(seconds=35)
    assert coord.start_interlock.pending
    assert not aioclient_mock.mock_calls


async def test_interpreted_phase_confirmed_poll_route(hass, aioclient_mock, freezer):
    """The normal entry and refresh route publishes raw and interpreted data."""
    entry, data, coord, _ = await machine(
        hass, aioclient_mock, MachMd="2", PrPh="4", SpinSp="8", RemTime="5"
    )
    body = json.loads(_IDLE_JSON)
    body["statusLavatrice"].update(MachMd="2", PrPh="2", SpinSp="8", RemTime="4")
    aioclient_mock.get(_STATUS_URL, json=body)
    await coord.async_refresh()
    await hass.async_block_till_done()
    state = _get_state(hass, "sensor", c.UNIQUE_ID_WASH_CYCLE_STATUS, entry.entry_id)
    assert state.state == "Wash"
    assert state.attributes["firmware_phase_code"] == 2
    assert state.attributes["physical_phase_reliable"] is False
    assert state.attributes["interpreted_phase"] == "spin"
    assert len(aioclient_mock.mock_calls) == 1

    original = coord.data
    stamp = coord.last_successful_read
    with patch.object(coord, "data", replace(original)):
        assert coord.interpreted_phase is None
    with patch.object(coord, "statistics_pending", True):
        assert coord.interpreted_phase is None
    aioclient_mock.clear_requests()
    data[c.DATA_KEY_WRITE_PENDING] = 1
    try:
        await coord.async_refresh()
        assert coord.interpreted_phase is None
        assert coord.last_successful_read == stamp
        assert not aioclient_mock.mock_calls
    finally:
        data[c.DATA_KEY_WRITE_PENDING] = 0

    with patch.object(
        coord.client,
        "status_with_retry",
        side_effect=[CandyStatusNotReady("NO GET"), TimeoutError(), original],
    ) as fetch:
        await coord.async_refresh()
        assert coord.interpreted_phase is None
        assert coord.last_successful_read == stamp
        await coord.async_refresh()
        assert coord.interpreted_phase is None
        assert coord.last_successful_read == stamp
        await coord.async_refresh()
        assert coord.interpreted_phase == "spin"
        assert fetch.await_count == 3

    freezer.tick(timedelta(seconds=91))
    assert coord.interpreted_phase is None
    freezer.tick(timedelta(seconds=270))
    new_sample = replace(original, program_state=WashProgramState.WASH)
    with patch.object(
        coord.client, "status_with_retry", return_value=new_sample
    ) as read:
        await coord.async_refresh()
        read.assert_awaited_once()
    assert coord.status_fresh
    assert coord.interpreted_phase is None
    assert not aioclient_mock.mock_calls


async def test_standalone_spin_from_initial_confirmed_read(hass, aioclient_mock):
    """A synthetic catalog identifies the dedicated program on initial setup."""
    program = deepcopy(_COTTON)
    program["program"]["name"] = "DUAL_WM_WD_PROGRAM_NAME_DRAIN_SPIN"
    body = json.loads(_IDLE_JSON)
    body["statusLavatrice"].update(MachMd="2", PrPh="2", RemTime="5")
    entry = await _init_full_control_custom(
        hass,
        aioclient_mock,
        json.dumps(body),
        {**_CBDO, c.CONF_KEY_PROGRAMS: [program]},
    )
    state = _get_state(hass, "sensor", c.UNIQUE_ID_WASH_CYCLE_STATUS, entry.entry_id)
    assert state.state == "Wash"
    assert state.attributes["interpreted_phase"] == "spin"
    assert state.attributes["firmware_phase_code"] == 2
    assert state.attributes["physical_phase_reliable"] is False
