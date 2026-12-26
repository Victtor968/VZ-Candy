"""Check elapsed time at Home Assistant's entity boundary with a synthetic CBDO."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest

from custom_components.vz_candy import const as c

from .test_cycle_preview import _preview, _program
from .test_firmware import machine
from .test_release_guardrails import _status
from .test_remote_button_guards import _writes
from .test_review_findings import _STATUS_URL, _get_state

_START = c.UNIQUE_ID_WASH_SCHEDULED_START
_FINISH = c.UNIQUE_ID_WASH_SCHEDULED_FINISH
_DURATION = c.UNIQUE_ID_WASH_ESTIMATED_DURATION


@pytest.fixture
def rome_timezone():
    original = dt_util.DEFAULT_TIME_ZONE
    dt_util.set_default_time_zone(ZoneInfo("Europe/Rome"))
    try:
        yield
    finally:
        dt_util.set_default_time_zone(original)


def _utc(value):
    timestamp = datetime.fromisoformat(value)
    assert timestamp.tzinfo is not None
    return timestamp.astimezone(UTC)


@pytest.mark.parametrize("unit", ["h", "s"])
async def test_duration_display_unit_cannot_rescale_finish(
    hass, aioclient_mock, freezer, unit
):
    """Change the configured unit, then change the combination and the delay."""
    origin = datetime(2026, 12, 26, 0, 0, 17, tzinfo=UTC)
    freezer.move_to(origin)
    entry, read, choose = await _preview(hass, aioclient_mock, _program())
    await choose(c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, "wash_and_dry")
    await choose(c.UNIQUE_ID_WASH_DRY_SELECT, "iron_dry")
    assert read(_DURATION) == "129"
    duration_id = _get_state(hass, "sensor", _DURATION, entry.entry_id).entity_id
    er.async_get(hass).async_update_entity_options(
        duration_id, "sensor", {"unit_of_measurement": unit}
    )
    await hass.async_block_till_done()
    await choose(c.UNIQUE_ID_WASH_DELAY_NUMBER, 120)
    assert _utc(read(_START)) == origin + timedelta(hours=2)
    assert _utc(read(_FINISH)) == origin + timedelta(hours=4, minutes=9)
    assert float(read(_DURATION)) == pytest.approx(2.15 if unit == "h" else 7740)

    # 199 minutes has no finite decimal representation in hours.
    await choose(c.UNIQUE_ID_WASH_DRY_SELECT, "cupboard_dry")
    assert hass.states.get(duration_id).attributes["unit_of_measurement"] == unit
    assert _utc(read(_FINISH)) == origin + timedelta(minutes=319)
    await choose(c.UNIQUE_ID_WASH_DELAY_NUMBER, 0)
    assert _utc(read(_FINISH)) == origin + timedelta(minutes=199)
    assert read(_START) == "unavailable"
    assert not _writes(aioclient_mock)


@pytest.mark.usefixtures("rome_timezone")
@pytest.mark.parametrize(
    "day", ["2026-03-29", "2026-10-25", "2026-12-26"], ids=["spring", "fall", "winter"]
)
@pytest.mark.parametrize("delay", [0, 120])
async def test_preview_uses_elapsed_minutes_across_rome_clock_changes(
    hass, aioclient_mock, freezer, day, delay
):
    """Both the wait and the cycle must have the selected elapsed durations."""
    origin = datetime.fromisoformat(f"{day}T00:30:25+00:00")
    freezer.move_to(origin)
    _, read, choose = await _preview(hass, aioclient_mock, _program())
    await choose(c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, "wash_and_dry")
    await choose(c.UNIQUE_ID_WASH_DRY_SELECT, "iron_dry")
    assert read(_DURATION) == "129"
    if delay:
        await choose(c.UNIQUE_ID_WASH_DELAY_NUMBER, delay)
        start = _utc(read(_START))
        assert start - origin == timedelta(hours=2)
    else:
        assert read(_START) == "unavailable"
        start = origin
    assert _utc(read(_FINISH)) - start == timedelta(minutes=129)
    assert not _writes(aioclient_mock)


async def _poll(hass, http, coord, payload):
    assert not _writes(http)
    http.clear_requests()
    http.get(_STATUS_URL, json=payload)
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert http.mock_calls and not _writes(http)


@pytest.mark.parametrize("mode", ["2", "3"], ids=["running", "paused"])
async def test_cached_minutes_keep_original_finish_until_expiry_and_recovery(
    hass, aioclient_mock, freezer, mode
):
    """An unavailable sample cannot slide the ETA or renew command eligibility."""
    origin = datetime(2026, 12, 26, 23, 45, 37, tzinfo=UTC)
    freezer.move_to(origin)
    entry, _, coord, _ = await machine(
        hass, aioclient_mock, MachMd=mode, PrPh="2", RemTime="45"
    )
    finish_id = _get_state(hass, "sensor", _FINISH, entry.entry_id).entity_id
    expected = origin + timedelta(minutes=45)
    assert _utc(hass.states.get(finish_id).state) == expected
    for seconds in (30, 359):
        freezer.move_to(origin + timedelta(seconds=seconds))
        await _poll(hass, aioclient_mock, coord, {"response": "NO GET"})
        assert coord.last_update_success and not coord.status_fresh
        assert coord.last_successful_read == origin
        assert _utc(hass.states.get(finish_id).state) == expected

    freezer.move_to(origin + timedelta(seconds=360))
    await _poll(hass, aioclient_mock, coord, {"response": "NO GET"})
    assert not coord.last_update_success and not coord.status_fresh
    assert hass.states.get(finish_id).state == "unavailable"

    recovery = origin + timedelta(minutes=7)
    freezer.move_to(recovery)
    await _poll(
        hass, aioclient_mock, coord, _status(MachMd="2", PrPh="2", RemTime="31")
    )
    assert coord.status_fresh and coord.last_successful_read == recovery
    assert _utc(hass.states.get(finish_id).state) == recovery + timedelta(minutes=31)


@pytest.mark.usefixtures("rome_timezone")
async def test_confirmed_schedule_keeps_start_and_adjusts_only_reported_duration(
    hass, aioclient_mock, freezer
):
    """A smaller hour register must not shift a confirmed start across DST."""
    origin = datetime(2026, 3, 29, 0, 30, 23, tzinfo=UTC)
    freezer.move_to(origin)
    fields = {"MachMd": "5", "DelVal": "2", "RemTime": "129", "DryT": "3"}
    entry, _, coord, _ = await machine(hass, aioclient_mock, **fields)

    def verify(minutes):
        start = _get_state(hass, "sensor", _START, entry.entry_id)
        finish = _get_state(hass, "sensor", _FINISH, entry.entry_id)
        assert _utc(start.state) == origin + timedelta(hours=2)
        assert _utc(finish.state) - _utc(start.state) == timedelta(minutes=minutes)

    verify(129)
    freezer.tick(timedelta(minutes=21))
    await _poll(hass, aioclient_mock, coord, _status(**fields))
    verify(129)
    freezer.tick(timedelta(minutes=46))
    fields.update(DelVal="1", RemTime="126")
    await _poll(hass, aioclient_mock, coord, _status(**fields))
    assert coord.status_fresh and coord.data.delay_value == 60
    verify(126)


@pytest.mark.parametrize(
    ("value", "unit"),
    [("2.15", "kWh"), ("1.5", "min"), ("nan", "h"), ("0", "h"), ("59", "s")],
)
async def test_invalid_or_partial_minutes_clear_the_estimate(
    hass, aioclient_mock, freezer, value, unit
):
    """The catalog uses whole minutes. Do not truncate arbitrary input."""
    origin = datetime(2026, 12, 26, 10, 0, tzinfo=UTC)
    freezer.move_to(origin)
    entry, read, _ = await _preview(hass, aioclient_mock, _program())
    duration = _get_state(hass, "sensor", _DURATION, entry.entry_id)
    assert _utc(read(_FINISH)) == origin + timedelta(minutes=49)
    hass.states.async_set(duration.entity_id, value, {"unit_of_measurement": unit})
    await hass.async_block_till_done()
    assert read(_FINISH) == "unavailable"
    hass.states.async_set(duration.entity_id, "2.15", {"unit_of_measurement": "h"})
    await hass.async_block_till_done()
    assert _utc(read(_FINISH)) == origin + timedelta(minutes=129)
    assert not _writes(aioclient_mock)
