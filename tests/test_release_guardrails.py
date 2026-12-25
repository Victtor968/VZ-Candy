"""Exercise release regressions through HA and the simulated HTTP transport."""

import asyncio
from contextlib import suppress
from copy import deepcopy
from dataclasses import replace
import json
import logging
from time import monotonic
from unittest.mock import Mock, patch

import aiohttp
from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.vz_candy import const as c
from custom_components.vz_candy.button import WashStartButton
from custom_components.vz_candy.client import parse_wash_programs
from custom_components.vz_candy.helpers import command_settling_delay
from custom_components.vz_candy.provisioning import prepare_entry, validate_entry

from .common import init_integration
from .test_firmware import machine
from .test_remote_button_guards import _writes
from .test_review_findings import (
    _CBDO,
    _FULL_CONTROL,
    _PREPARE_URL,
    _STATISTICS_URL,
    _STATUS_URL,
    _WRITE_URL,
    _get_state,
)
from .test_setup import _CATALOG, _FORM, configure, stub
from .test_write_entities_washing_machine import _COTTON, _IDLE_JSON, _add_stats_mocks


def _status(**changes):
    body = json.loads(_IDLE_JSON)
    body["statusLavatrice"].update(changes)
    return body


def _button(hass, entry, uid=c.UNIQUE_ID_WASH_START_BUTTON):
    return _get_state(hass, "button", uid, entry.entry_id)


async def _press(hass, entry, uid=c.UNIQUE_ID_WASH_START_BUTTON):
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": _button(hass, entry, uid).entity_id},
        blocking=True,
    )


async def _blocked(hass, entry, http):
    before = len(_writes(http))
    with suppress(HomeAssistantError):
        await _press(hass, entry)
    assert len(_writes(http)) == before
    assert _button(hass, entry).state == "unavailable"


@pytest.mark.parametrize(
    "reply", ["SUCCESS", "", " \x00 ", "timeout", "invalid", "cancelled", "503"]
)
@pytest.mark.parametrize("minutes", [0, 120])
async def test_idle_cannot_rearm_start(hass, aioclient_mock, reply, minutes):
    http = aioclient_mock
    entry, data, coord, _ = await machine(hass, http)
    num = _get_state(hass, "number", c.UNIQUE_ID_WASH_DELAY_NUMBER, entry.entry_id)
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": num.entity_id, "value": minutes},
        blocking=True,
    )
    http.get(_STATUS_URL, text=_IDLE_JSON)
    if reply in {"timeout", "cancelled"}:
        http.get(
            _WRITE_URL,
            exc=TimeoutError() if reply == "timeout" else asyncio.CancelledError(),
        )
    else:
        http.get(_WRITE_URL, text=reply, status=503 if reply == "503" else 200)
    if reply in {"timeout", "invalid", "cancelled", "503"}:
        with pytest.raises(
            asyncio.CancelledError if reply == "cancelled" else HomeAssistantError
        ):
            await _press(hass, entry)
    else:
        await _press(hass, entry)
    assert data[c.DATA_KEY_WRITE_PENDING] == 0
    (request,) = _writes(http)
    assert request[1].query["DelVl" if minutes else "StSt"] == ("2" if minutes else "1")
    await coord.async_refresh()
    assert coord.status_fresh
    await _blocked(hass, entry, http)
    _add_stats_mocks(http)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await _blocked(hass, entry, http)
    assert len(_writes(http)) == 1


async def test_actual_settling_delay_still_blocks_second_start(hass, aioclient_mock):
    entry, _, _, _ = await machine(hass, aioclient_mock)
    aioclient_mock.get(_STATUS_URL, text=_IDLE_JSON)
    aioclient_mock.get(_WRITE_URL, text="SUCCESS")
    with patch(
        "custom_components.vz_candy.remote_button.command_settling_delay",
        wraps=command_settling_delay,
    ):
        start = monotonic()
        await _press(hass, entry)
        assert monotonic() - start >= 14.5
        await _blocked(hass, entry, aioclient_mock)
    assert len(_writes(aioclient_mock)) == 1


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("maximum_temperature", 999),
        ("maximum_spin_speed", 9999),
        ("minimum_soil_level", -10),
        ("maximum_soil_level", 999),
        ("default_soil_level", 999),
        ("pr_code", -50),
        ("selector_position_dry", 999),
        ("pr_code", "bad"),
        ("selector_position_dry", -2),
        ("default_temperature", 31.5),
        ("default_spin_speed", True),
        ("maximum_temperature", None),
        ("maximum_spin_speed", 801),
        ("dry", "yes"),
        ("steam", "bad"),
        ("available_options", []),
        ("default_spin_speed", 950),
        ("program_type", False),
    ],
)
async def test_invalid_catalog_rejected_at_both_boundaries(
    hass, aioclient_mock, field, value
):
    raw = {
        "name": "SPECIAL_49",
        "position": 1,
        "parameters": {"selector_position": 1, field: value},
    }
    stub(aioclient_mock)
    catalog = {**_CATALOG, c.CONF_KEY_PROGRAMS: [raw]}
    result = await configure(
        hass, dict(_FORM, control=True, catalog=json.dumps(catalog))
    )
    assert not aioclient_mock.mock_calls
    assert result["errors"] == {"base": "invalid"}
    data = prepare_entry(hass, _FORM)
    with pytest.raises(ValueError):
        validate_entry(hass, data | catalog | {c.CONF_KEY_MODE: c.MODE_FULL_CONTROL})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("minimum_soil_level", "-10"),
        ("maximum_soil_level", "0"),
        ("default_soil_level", "999"),
        ("maximum_temperature", "30"),
        ("maximum_spin_speed", "700"),
    ],
)
async def test_legacy_invalid_parameter_never_reaches_transport(
    hass, aioclient_mock, field, value
):
    program = deepcopy(_COTTON)
    for wrapper in program["program"]["command_parameters"]:
        item = wrapper["command_parameter"]
        if item["name"] == field:
            item["validation"] = value
    with pytest.raises(ValueError):
        prepare_entry(
            hass,
            dict(
                _FORM,
                control=True,
                catalog=json.dumps(_CATALOG | {c.CONF_KEY_PROGRAMS: [program]}),
            ),
        )
    assert not aioclient_mock.mock_calls


@pytest.mark.parametrize(
    ("dry", "cotton", "synthetic", "total"),
    [
        ({}, None, None, None),
        ({"DryCotton60": "2"}, 2, None, None),
        ({"DrySynt60": "0"}, None, 0, None),
        ({"DryCotton60": 0, "DrySynt60": "0"}, 0, 0, 0),
        ({"DryCotton60": 2, "DrySynt60": "3"}, 2, 3, 5),
    ],
)
async def test_absence_is_distinct_from_zero(
    hass, aioclient_mock, dry, cotton, synthetic, total
):
    entry = await init_integration(
        hass,
        aioclient_mock,
        _IDLE_JSON,
        json.dumps({"statusCounters": {"Temp0to30": "51", **dry}}),
        _CBDO | _FULL_CONTROL,
    )
    stats = hass.data[c.DOMAIN][entry.entry_id][c.DATA_KEY_STATS_COORDINATOR]
    assert stats.data.total_cycles == 51
    assert stats.data.drying_cotton_cycles == cotton
    assert stats.data.drying_synthetic_cycles == synthetic
    assert stats.data.total_drying_cycles == total
    assert stats.statistics_stale is (total is None)
    state = _get_state(
        hass, "sensor", c.UNIQUE_ID_WASH_DRY_TOTAL_CYCLES, entry.entry_id
    )
    assert state.state == ("unknown" if total is None else str(total))
    if total is None:
        assert state.attributes["statistics_status"] == "unknown"
        wash = _get_state(hass, "sensor", c.UNIQUE_ID_WASH_TOTAL_CYCLES, entry.entry_id)
        assert (
            wash.state == "51" and wash.attributes.get("statistics_status") != "cached"
        )


@pytest.mark.parametrize("reply", ["ERROR", "NO GET"])
async def test_definite_rejection_does_not_lock_out_user(hass, aioclient_mock, reply):
    entry, _, coord, _ = await machine(hass, aioclient_mock)
    aioclient_mock.get(_STATUS_URL, text=_IDLE_JSON)
    aioclient_mock.get(_WRITE_URL, text=reply)
    with pytest.raises(HomeAssistantError, match="rejected"):
        await _press(hass, entry)
    assert len(_writes(aioclient_mock)) == 1
    assert coord.status_fresh and _button(hass, entry).state != "unavailable"
    aioclient_mock.clear_requests()
    aioclient_mock.get(_STATUS_URL, json=_status(MachMd="2", PrPh="2"))
    aioclient_mock.get(_WRITE_URL, text="OK")
    await _press(hass, entry)
    assert len(_writes(aioclient_mock)) == 1
    await _blocked(hass, entry, aioclient_mock)


@pytest.mark.parametrize("mode", ["2", "3", "5"])
async def test_confirmed_activity_permits_stop_then_next_cycle(
    hass, aioclient_mock, mode
):
    entry, _, coord, _ = await machine(hass, aioclient_mock)
    aioclient_mock.get(_WRITE_URL, text="")
    aioclient_mock.get(
        _STATUS_URL, json=_status(MachMd=mode, DelVal="2" if mode == "5" else "0")
    )
    await _press(hass, entry)
    await _blocked(hass, entry, aioclient_mock)
    assert coord.status_fresh
    assert _button(hass, entry, c.UNIQUE_ID_WASH_STOP_BUTTON).state != "unavailable"
    aioclient_mock.clear_requests()
    aioclient_mock.get(_WRITE_URL, text="SUCCESS")
    aioclient_mock.get(_STATUS_URL, text=_IDLE_JSON)
    await _press(hass, entry, c.UNIQUE_ID_WASH_STOP_BUTTON)
    await coord.async_refresh()
    assert _button(hass, entry).state != "unavailable"
    assert [w[1].query["StSt"] for w in _writes(aioclient_mock)] == ["0"]
    await _press(hass, entry)
    assert [w[1].query["StSt"] for w in _writes(aioclient_mock)] == ["0", "1"]


async def test_rearm_requires_direct_evidence(hass, aioclient_mock, caplog):
    entry, _, coord, _ = await machine(hass, aioclient_mock)
    aioclient_mock.get(_WRITE_URL, text="")
    aioclient_mock.get(_STATUS_URL, json={"response": "NO GET"})
    await _press(hass, entry)
    assert "Execution unconfirmed" in caplog.text
    assert len(_writes(aioclient_mock)) == 1
    assert coord.start_interlock.pending
    with patch.object(coord.client, "status", side_effect=TimeoutError):
        for _ in range(3):
            await coord.async_refresh()
    assert not coord.status_confirmed and coord.start_interlock.pending
    for changes in ({"WiFiStatus": "?"}, {}, {"MachMd": "7"}, {}):
        aioclient_mock.clear_requests()
        aioclient_mock.get(_STATUS_URL, json=_status(**changes))
        _add_stats_mocks(aioclient_mock)
        await coord.async_refresh()
        await hass.async_block_till_done()
        await _blocked(hass, entry, aioclient_mock)
    for remote in ("0", "1"):
        aioclient_mock.clear_requests()
        aioclient_mock.get(_STATUS_URL, json=_status(WiFiStatus=remote))
        await coord.async_refresh()
        assert (_button(hass, entry).state != "unavailable") == (remote == "1")
        assert not _writes(aioclient_mock)
    await hass.config_entries.async_remove(entry.entry_id)
    assert f"vz_candy_start_interlock_{entry.entry_id}" not in hass.data


async def test_counter_recovery_cannot_invent_missing_groups(hass, aioclient_mock):
    entry, _, _, stats = await machine(hass, aioclient_mock)
    for counters, expected, stale in [
        ({"Temp40": 390, "DryCotton60": 5, "DrySynt60": 1}, (390, 6), False),
        ({"Temp40": 391, "DryCotton60": 7}, (390, 6), True),
        ({"Temp40": 392}, (390, 6), True),
        ({"Temp40": 392, "DryCotton60": 7, "DrySynt60": 1}, (392, 8), False),
    ]:
        aioclient_mock.clear_requests()
        aioclient_mock.get(_PREPARE_URL, text="OK")
        aioclient_mock.get(_STATISTICS_URL, json={"statusCounters": counters})
        await stats.async_refresh()
        assert (stats.data.total_cycles, stats.data.total_drying_cycles) == expected
        assert stats.statistics_stale is stale
        assert not _writes(aioclient_mock)


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("spin_speed", "oops"),
        ("temperature", 91),
        ("position", 0),
        ("options", True),
        ("soil_level", -1),
        ("spin_speed", 950),
    ],
)
async def test_recipe_input_before_fallback(hass, aioclient_mock, field, bad):
    recipe = {
        "position": 15,
        "name": "UNKNOWN",
        "spin_speed": "MAX",
        "parent": 1,
        "temperature": 30,
    }
    for change in ({}, {"spin_speed": "800"}):
        catalog = _CATALOG | {c.CONF_KEY_DOWNLOADABLE_PROGRAMS: [recipe | change]}
        data = prepare_entry(
            hass, dict(_FORM, control=True, catalog=json.dumps(catalog))
        )
        assert data[c.CONF_KEY_DOWNLOADABLE_PROGRAMS] == [recipe | change]
    catalog = _CATALOG | {c.CONF_KEY_DOWNLOADABLE_PROGRAMS: [recipe | {field: bad}]}
    with pytest.raises(ValueError):
        prepare_entry(hass, dict(_FORM, control=True, catalog=json.dumps(catalog)))
    assert not aioclient_mock.mock_calls


@pytest.mark.parametrize("reply", ["", " \x00 ", "OK", "SUCCESS"])
@pytest.mark.parametrize("debug", [True, False])
async def test_transport_returns_ack_separately_from_execution(
    hass, aioclient_mock, caplog, reply, debug
):
    _, data, _, _ = await machine(hass, aioclient_mock)
    caplog.set_level(
        logging.DEBUG if debug else logging.WARNING,
        logger="custom_components.vz_candy.washer_start",
    )
    aioclient_mock.get(_WRITE_URL, text=reply)
    result = await data[c.DATA_KEY_CLIENT].send_washer_start("Write=1&StSt=1&PrNm=1")
    assert result is not None
    assert result.value == (
        "acknowledged" if reply in {"OK", "SUCCESS"} else "unconfirmed"
    )
    if debug and result.value == "unconfirmed":
        assert "outcome=unconfirmed" in caplog.text
        assert "http_200_without_rejection" not in caplog.text
    assert len(_writes(aioclient_mock)) == 1


@pytest.mark.parametrize(
    "bad",
    [
        {"min_soil_level": -10, "default_soil_level": 999},
        {"pr_code": -1},
        {"max_spin_speed": 1550},
        {"selector_position_dry": 999},
    ],
)
async def test_corrupted_in_memory_program_rejected_before_io(
    hass, aioclient_mock, bad
):
    entry, data, coord, _ = await machine(hass, aioclient_mock)
    program = parse_wash_programs([_COTTON])[0]
    btn = WashStartButton(
        coord, entry, data[c.DATA_KEY_CLIENT], [replace(program, **bad)], []
    )
    btn.hass = hass
    soil = _get_state(hass, "select", c.UNIQUE_ID_WASH_SOIL_SELECT, entry.entry_id)
    hass.states.async_set(soil.entity_id, "unknown")
    aioclient_mock.get(_WRITE_URL, text="SUCCESS")
    aioclient_mock.get(_STATUS_URL, text=_IDLE_JSON)
    with pytest.raises(HomeAssistantError, match="Invalid catalog program"):
        await btn.async_press()
    assert not aioclient_mock.mock_calls
    assert not coord.start_interlock.pending


@pytest.mark.parametrize("reply", ["", "SUCCESS"])
async def test_empty_stop_stays_distinct_from_confirmed_stop(
    hass, aioclient_mock, caplog, reply
):
    entry, _, coord, _ = await machine(hass, aioclient_mock, MachMd="2", PrPh="2")
    aioclient_mock.get(_WRITE_URL, text=reply)
    aioclient_mock.get(_STATUS_URL, json=_status(MachMd="2", PrPh="2"))
    await _press(hass, entry, c.UNIQUE_ID_WASH_STOP_BUTTON)
    assert ("Execution unconfirmed" in caplog.text) is (reply == "")
    assert [w[1].query["StSt"] for w in _writes(aioclient_mock)] == ["0"]
    assert coord.data.machine_state.code == 2
    assert _button(hass, entry, c.UNIQUE_ID_WASH_STOP_BUTTON).state != "unavailable"
    await _blocked(hass, entry, aioclient_mock)


async def test_off_from_firmware_allows_new_user_action(hass, aioclient_mock):
    entry, _, coord, _ = await machine(hass, aioclient_mock)
    aioclient_mock.get(_WRITE_URL, text="SUCCESS")
    aioclient_mock.get(_STATUS_URL, text=_IDLE_JSON)
    await _press(hass, entry)
    await _blocked(hass, entry, aioclient_mock)
    for code in ("0", "1"):
        aioclient_mock.clear_requests()
        aioclient_mock.get(_STATUS_URL, json=_status(MachMd=code))
        await coord.async_refresh()
        assert not _writes(aioclient_mock)
    assert _button(hass, entry).state != "unavailable"
    aioclient_mock.get(_WRITE_URL, text="SUCCESS")
    await _press(hass, entry)
    assert len(_writes(aioclient_mock)) == 1


@pytest.mark.parametrize("reply", ["ERROR", "NO GET", "connect"])
async def test_stop_failure_never_becomes_start_or_automatic_retry(
    hass, aioclient_mock, reply
):
    entry, _, coord, _ = await machine(hass, aioclient_mock, MachMd="2", PrPh="2")
    if reply == "connect":
        aioclient_mock.get(
            _WRITE_URL, exc=aiohttp.ClientConnectorError(Mock(), OSError("offline"))
        )
    else:
        aioclient_mock.get(_WRITE_URL, text=reply)
    aioclient_mock.get(_STATUS_URL, json=_status(MachMd="2", PrPh="2"))
    with pytest.raises(
        HomeAssistantError, match="Cannot connect" if reply == "connect" else "rejected"
    ):
        await _press(hass, entry, c.UNIQUE_ID_WASH_STOP_BUTTON)
    assert [w[1].query["StSt"] for w in _writes(aioclient_mock)] == ["0"]
    assert coord.status_fresh and coord.data.machine_state.code == 2
    assert _button(hass, entry, c.UNIQUE_ID_WASH_STOP_BUTTON).state != "unavailable"
    await _blocked(hass, entry, aioclient_mock)


async def test_deeply_nested_catalog_refused_without_network(hass, aioclient_mock):
    catalog = "[" * 5000 + "]" * 5000
    result = await configure(hass, dict(_FORM, control=True, catalog=catalog))
    assert result["errors"] == {"base": "invalid"}
    assert not aioclient_mock.mock_calls
