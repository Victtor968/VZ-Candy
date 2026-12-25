"""CBDO-only contracts for interrupted status reads and restored schedules."""

from datetime import timedelta
from unittest.mock import patch

from custom_components.vz_candy import sensor

from .test_firmware import machine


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
