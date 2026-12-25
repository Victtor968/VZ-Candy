"""Additional CBDO checks for stale selections, telemetry and cached totals."""

from copy import deepcopy
from dataclasses import replace
import json
from unittest.mock import patch

from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.vz_candy import button, const as c, select
from custom_components.vz_candy.client.model import (
    MachineState,
    WashingMachineStatistics,
    WashingMachineStatus,
)
from custom_components.vz_candy.provisioning import prepare_entry, validate_entry

from .test_firmware import machine
from .test_profile_edges import preset
from .test_remote_button_guards import _writes
from .test_review_findings import _PREPARE_URL, _STATISTICS_URL, _get_state, _status
from .test_setup import _CATALOG, _FORM
from .test_write_entities_washing_machine import (
    _COTTON,
    _IDLE_JSON,
    _init_full_control_custom,
)


@pytest.mark.parametrize(
    ("field", "bad"), [("minimum_soil_level", "low"), ("maximum_soil_level", "high")]
)
async def test_stale_soil_selection_cannot_start(hass, aioclient_mock, field, bad):
    program = deepcopy(_COTTON)
    for wrapper in program["program"]["command_parameters"]:
        item = wrapper["command_parameter"]
        if item["name"] == field:
            item["validation"] = "2"
    entry = await _init_full_control_custom(
        hass, aioclient_mock, _IDLE_JSON, {c.CONF_KEY_PROGRAMS: [program]}
    )
    soil = _get_state(hass, "select", c.UNIQUE_ID_WASH_SOIL_SELECT, entry.entry_id)
    assert (
        bad not in soil.attributes["options"] and "normal" in soil.attributes["options"]
    )
    hass.states.async_set(soil.entity_id, bad)
    await hass.async_block_till_done()
    btn = _get_state(hass, "button", c.UNIQUE_ID_WASH_START_BUTTON, entry.entry_id)
    assert btn.state != "unavailable"
    with pytest.raises(HomeAssistantError, match="soil"):
        await hass.services.async_call(
            "button", "press", {"entity_id": btn.entity_id}, blocking=True
        )
    assert not _writes(aioclient_mock)
    assert not hass.data[c.DOMAIN][entry.entry_id].get(c.DATA_KEY_WRITE_PENDING)
    estimate = _get_state(
        hass, "sensor", c.UNIQUE_ID_WASH_ESTIMATED_DURATION, entry.entry_id
    )
    assert estimate.state == "unknown"


async def test_soil_options_bounded_by_program_and_labels(hass, aioclient_mock):
    entry, data, coord, _ = await machine(hass, aioclient_mock)
    base = preset(minimum_soil_level=2)
    soil = select.WashSoilSelect(coord, entry, data[c.DATA_KEY_CLIENT], [base])
    soil.update_for_program(base)
    assert soil.options == ["normal", "high"]
    with patch.object(soil, "async_write_ha_state") as publish:
        with pytest.raises(ValueError, match="soil"):
            await soil.async_select_option("low")
        publish.assert_not_called()
        assert soil.current_option == "high"
        await soil.async_select_option("normal")
        publish.assert_called_once()
    for lo, hi in [(-1, 3), (1, 10000), (255, 255)]:
        soil.update_for_program(replace(base, min_soil_level=lo, max_soil_level=hi))
        assert not soil.available and not soil.options and soil.current_option is None
    assert not aioclient_mock.mock_calls


@pytest.mark.parametrize(
    ("lo", "hi", "default", "temp", "choice"),
    [
        (2, 3, 2, 30, 1),
        (2, 3, 2, 90, 1),
        (1, 2, 2, 40, 3),
        (1, 1, 9, 90, 9),
        (255, 255, 255, 30, 1),
    ],
)
def test_soil_target_checked_after_temperature_conversion(
    lo, hi, default, temp, choice
):
    program = preset(
        minimum_soil_level=lo, maximum_soil_level=hi, default_soil_level=default
    )
    with pytest.raises(HomeAssistantError, match="soil"):
        button._build_dualtech_start_params(
            program, temp, choice, 800, 0, False, 0, 0, 0
        )


@pytest.mark.parametrize("minutes", [True, False])
@pytest.mark.parametrize("mode", [2, 3, 5])
def test_unrepresentable_runtime_rejected_before_publication(mode, minutes):
    payload = _status(mode, remaining=255 if minutes else 255 * 60)["statusLavatrice"]
    assert (
        WashingMachineStatus.from_json(
            payload, remaining_time_in_minutes=minutes
        ).remaining_minutes
        == 255
    )
    for invalid in [10**10 if minutes else 60 * 10**10, 10**400]:
        with pytest.raises(ValueError, match="remaining time"):
            WashingMachineStatus.from_json(
                dict(payload, RemTime=str(invalid)), remaining_time_in_minutes=minutes
            )


@pytest.mark.parametrize("duration", ["1e30", "inf"])
async def test_invalid_preview_duration_does_not_break_finish_sensor(
    hass, aioclient_mock, duration
):
    entry, _, _, _ = await machine(hass, aioclient_mock)
    src = _get_state(
        hass, "sensor", c.UNIQUE_ID_WASH_ESTIMATED_DURATION, entry.entry_id
    )
    finish = _get_state(
        hass, "sensor", c.UNIQUE_ID_WASH_SCHEDULED_FINISH, entry.entry_id
    )
    assert finish.state != "unavailable"
    hass.states.async_set(src.entity_id, duration)
    await hass.async_block_till_done()
    assert hass.states.get(finish.entity_id).state == "unavailable"
    hass.states.async_set(src.entity_id, "129")
    await hass.async_block_till_done()
    assert hass.states.get(finish.entity_id).state not in ("unknown", "unavailable")
    assert not aioclient_mock.mock_calls


def test_missing_counter_group_is_distinct_from_explicit_zero():
    assert WashingMachineStatistics.from_json({}) == WashingMachineStatistics(
        None, None, None, None
    )
    partial = {"Temp40": "0", "DryCotton60": "0"}
    assert WashingMachineStatistics.from_json(partial) == WashingMachineStatistics(
        0, None, 0, None
    )
    assert WashingMachineStatistics.from_json(
        dict(partial, DrySynt60=0)
    ) == WashingMachineStatistics(0, 0, 0, 0)


async def read_counters(stats, http, washed):
    http.clear_requests()
    http.get(_PREPARE_URL, json={"response": "SUCCESS"})
    http.get(
        _STATISTICS_URL,
        json={
            "statusCounters": {
                "Temp0to30": washed,
                "DrySynt60": "8",
                "DryCotton60": "4",
            }
        },
    )
    await stats.async_refresh()
    assert len(http.mock_calls) == 2 and not _writes(http)
    http.clear_requests()


@pytest.mark.parametrize("reason", ["writing", "off", "regression_after_rejection"])
async def test_statistics_freshness_tracks_actual_read(hass, aioclient_mock, reason):
    entry, data, status, stats = await machine(hass, aioclient_mock)
    http = aioclient_mock
    await read_counters(stats, http, 1200)
    assert not stats.statistics_stale
    if reason == "regression_after_rejection":
        http.get(_PREPARE_URL, json={"response": "NO GET"})
        await stats.async_refresh()
        assert stats.statistics_prepare_rejected
        await read_counters(stats, http, 1199)
    else:
        if reason == "writing":
            data[c.DATA_KEY_WRITE_PENDING] = 1
        else:
            status.async_set_updated_data(
                replace(status.data, machine_state=MachineState.OFF)
            )
        await stats.async_refresh()
        assert not http.mock_calls
        data[c.DATA_KEY_WRITE_PENDING] = 0
        status.async_set_updated_data(
            replace(status.data, machine_state=MachineState.IDLE)
        )
    await hass.async_block_till_done()
    assert stats.statistics_stale and not stats.statistics_prepare_rejected
    for uid, total in [
        (c.UNIQUE_ID_WASH_TOTAL_CYCLES, 1200),
        (c.UNIQUE_ID_WASH_DRY_TOTAL_CYCLES, 12),
    ]:
        state = _get_state(hass, "sensor", uid, entry.entry_id)
        assert (
            state.state == str(total)
            and state.attributes["statistics_status"] == "cached"
        )
    await read_counters(stats, http, 1201)
    assert not stats.statistics_stale and stats.data.total_cycles == 1201
    assert (
        "statistics_status"
        not in _get_state(
            hass, "sensor", c.UNIQUE_ID_WASH_TOTAL_CYCLES, entry.entry_id
        ).attributes
    )


async def test_deferred_partial_counters_no_longer_look_fresh(hass, aioclient_mock):
    entry, data, _, stats = await machine(hass, aioclient_mock)
    assert stats.partial_read
    data[c.DATA_KEY_WRITE_PENDING] = 1
    await stats.async_refresh()
    wash = _get_state(hass, "sensor", c.UNIQUE_ID_WASH_TOTAL_CYCLES, entry.entry_id)
    dry = _get_state(hass, "sensor", c.UNIQUE_ID_WASH_DRY_TOTAL_CYCLES, entry.entry_id)
    assert wash.state == "388" and wash.attributes.get("statistics_status") == "cached"
    assert dry.state == "unknown" and dry.attributes["statistics_status"] == "unknown"
    assert not aioclient_mock.mock_calls


@pytest.mark.parametrize("bad", [{}, "", False])
async def test_non_list_recipe_catalog_is_not_an_empty_list(hass, aioclient_mock, bad):
    catalog = _CATALOG | {c.CONF_KEY_DOWNLOADABLE_PROGRAMS: bad}
    with pytest.raises(ValueError):
        prepare_entry(hass, dict(_FORM, control=True, catalog=json.dumps(catalog)))
    with pytest.raises(ValueError):
        validate_entry(
            hass,
            prepare_entry(hass, _FORM)
            | catalog
            | {c.CONF_KEY_MODE: c.MODE_FULL_CONTROL},
        )
    assert not aioclient_mock.mock_calls


async def test_conflicting_catalog_parameters_rejected_before_io(hass, aioclient_mock):
    cotton = deepcopy(_COTTON)
    cotton["program"]["command_parameters"].insert(
        0, {"name": "selector_position", "validation": 0}
    )
    catalog = _CATALOG | {c.CONF_KEY_PROGRAMS: [cotton]}
    with pytest.raises(ValueError, match="Duplicate"):
        prepare_entry(hass, dict(_FORM, control=True, catalog=json.dumps(catalog)))
    with pytest.raises(ValueError, match="Duplicate"):
        validate_entry(
            hass,
            prepare_entry(hass, _FORM)
            | catalog
            | {c.CONF_KEY_MODE: c.MODE_FULL_CONTROL},
        )
    assert not aioclient_mock.mock_calls


@pytest.mark.parametrize("value", [True, 1.99, "1.5"])
def test_malformed_live_soil_level_never_becomes_a_selection(value):
    payload = dict(_status(1)["statusLavatrice"], SLevel=value)
    with pytest.raises(ValueError, match="Malformed numeric"):
        WashingMachineStatus.from_json(payload, remaining_time_in_minutes=True)


@pytest.mark.parametrize(
    "invalid", ["inf", "1e30", "nan", "-60", "120.5", "1440", "bad"]
)
async def test_invalid_delay_clears_both_preview_times(hass, aioclient_mock, invalid):
    entry, _, _, _ = await machine(hass, aioclient_mock)
    source = _get_state(hass, "number", c.UNIQUE_ID_WASH_DELAY_NUMBER, entry.entry_id)
    ids = [
        _get_state(hass, "sensor", uid, entry.entry_id).entity_id
        for uid in (c.UNIQUE_ID_WASH_SCHEDULED_START, c.UNIQUE_ID_WASH_SCHEDULED_FINISH)
    ]
    for value, valid in [("120", True), (invalid, False), ("60", True)]:
        hass.states.async_set(source.entity_id, value)
        await hass.async_block_till_done()
        for eid in ids:
            assert (hass.states.get(eid).state != "unavailable") is valid
    assert not aioclient_mock.mock_calls


@pytest.mark.parametrize("mode", ["2", "3", "5"])
async def test_in_range_duration_may_still_overflow_a_calendar(
    hass, aioclient_mock, mode
):
    entry, _, coord, _ = await machine(
        hass,
        aioclient_mock,
        MachMd=mode,
        DelVal="2" if mode == "5" else "0",
        RemTime="5000000000",
    )
    assert coord.data.remaining_minutes == 5_000_000_000
    finish = _get_state(
        hass, "sensor", c.UNIQUE_ID_WASH_SCHEDULED_FINISH, entry.entry_id
    )
    assert finish.state == "unavailable" and not aioclient_mock.mock_calls
