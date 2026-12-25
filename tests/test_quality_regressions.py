"""Regression cases for malformed telemetry and concurrent command validation."""

from copy import deepcopy
from datetime import timedelta
import json
import logging
import traceback
from unittest.mock import AsyncMock, patch

import aiohttp
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import ConfigEntryError, HomeAssistantError
from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.vz_candy import const as c
from custom_components.vz_candy.client.model import WashingMachineStatistics
from custom_components.vz_candy.client.washer_start_diagnostics import (
    WasherStartDiagnostics,
)
from custom_components.vz_candy.helpers import restore_last_known_statistics

from . import test_write_entities_washing_machine as wash_tests
from .common import init_integration
from .test_firmware import machine
from .test_queued_writes import _at_limiter
from .test_remote_button_guards import _writes
from .test_review_findings import (
    _CBDO,
    _FULL_CONTROL,
    _INITIAL_STATISTICS,
    _PREPARE_URL,
    _STATISTICS_URL,
    _STATUS_URL,
    _WRITE_URL,
    _get_state,
)
from .test_write_entities_washing_machine import (
    _COTTON,
    _IDLE_JSON,
    _RAPID,
    _init_full_control_custom,
)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("MachMd", 1.5),
        ("PrPh", False),
        ("Pr", 1.8),
        ("Temp", -1),
        ("SpinSp", -1),
        ("RemTime", 0.9),
        ("DelVal", 2.5),
    ],
)
async def test_malformed_register_does_not_confirm_status(
    hass, aioclient_mock, field, value
):
    _, _, coordinator, _ = await machine(hass, aioclient_mock)
    confirmed = coordinator.last_successful_read
    body = json.loads(_IDLE_JSON)
    body["statusLavatrice"][field] = value
    aioclient_mock.get(_STATUS_URL, json=body)
    await coordinator.async_refresh()
    assert not coordinator.status_fresh
    assert coordinator.last_successful_read == confirmed
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize(
    "replacement",
    [
        {"Temp0to30": 1201, "Temp40": "invalid", "DryCotton60": 4, "DrySynt60": 9},
        {"Temp0to30": 1201, "DryCotton60": 3, "DrySynt60": 10},
        {"Temp0to30": 1201, "DryCotton60": 4, "DrySynt60": 9, "DrySynt30": True},
    ],
)
async def test_invalid_or_regressive_statistics_keep_confirmed_components(
    hass, aioclient_mock, replacement
):
    _, _, _, statistics = await machine(hass, aioclient_mock)
    aioclient_mock.get(_PREPARE_URL, json={"response": "SUCCESS"})
    aioclient_mock.get(
        _STATISTICS_URL,
        json={"statusCounters": {"Temp0to30": 1200, "DryCotton60": 4, "DrySynt60": 8}},
    )
    await statistics.async_refresh()
    previous = statistics.data
    assert previous.total_cycles == 1200
    aioclient_mock.clear_requests()
    aioclient_mock.get(_PREPARE_URL, json={"response": "SUCCESS"})
    aioclient_mock.get(_STATISTICS_URL, json={"statusCounters": replacement})
    await statistics.async_refresh()
    assert statistics.data == previous
    assert statistics.statistics_stale


async def test_reprogrammed_delay_has_new_anchor(hass, aioclient_mock, freezer):
    _, _, coordinator, _ = await machine(
        hass, aioclient_mock, MachMd="5", DelVal="2", DryT="3"
    )
    initial = coordinator.wash_scheduled_start
    assert initial is not None
    freezer.tick(timedelta(minutes=5))
    body = json.loads(_IDLE_JSON)
    body["statusLavatrice"].update(MachMd="5", DelVal="3", DryT="2")
    aioclient_mock.get(_STATUS_URL, json=body)
    await coordinator.async_refresh()
    confirmed = coordinator.last_successful_read
    assert confirmed is not None
    assert coordinator.wash_scheduled_start == confirmed + timedelta(hours=3)
    anchor = coordinator.wash_scheduled_start
    freezer.tick(timedelta(hours=1))
    aioclient_mock.clear_requests()
    body["statusLavatrice"]["DelVal"] = "2"
    aioclient_mock.get(_STATUS_URL, json=body)
    await coordinator.async_refresh()
    assert coordinator.wash_scheduled_start == anchor


async def test_queued_stop_rejects_changed_program(hass, aioclient_mock):
    entry, data, coordinator, _ = await machine(
        hass, aioclient_mock, MachMd="2", PrPh="2"
    )
    state = _get_state(hass, "button", c.UNIQUE_ID_WASH_STOP_BUTTON, entry.entry_id)
    aioclient_mock.get(_WRITE_URL, json={"response": "SUCCESS"})
    operation = hass.services.async_call(
        "button", "press", {"entity_id": state.entity_id}, blocking=True
    )
    async with _at_limiter(data[c.DATA_KEY_CLIENT], operation) as task:
        coordinator.data.program += 1
    with pytest.raises(HomeAssistantError, match="command is unavailable"):
        await task
    assert not _writes(aioclient_mock)


async def test_start_diagnostic_does_not_log_untrusted_query_values(caplog):
    logger = "custom_components.vz_candy.washer_start"
    with caplog.at_level(logging.DEBUG, logger=logger):
        await WasherStartDiagnostics().send(
            "PrNm=private-canary&Option=private-canary&Dry=private-canary",
            AsyncMock(),
            lambda: 0.0,
        )
    assert "private-canary" not in caplog.text
    assert "PrNm=invalid Option=invalid Dry=invalid" in caplog.text


async def test_failed_platform_setup_does_not_leave_runtime(hass, aioclient_mock):
    with patch.object(
        hass.config_entries,
        "async_forward_entry_setups",
        side_effect=ConfigEntryError("simulated setup failure"),
    ):
        entry = await init_integration(
            hass, aioclient_mock, _IDLE_JSON, _INITIAL_STATISTICS, _CBDO | _FULL_CONTROL
        )
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert entry.entry_id not in hass.data.get(c.DOMAIN, {})


async def test_oversized_status_cannot_be_confirmed(hass, aioclient_mock):
    _, _, coordinator, _ = await machine(hass, aioclient_mock)
    confirmed = coordinator.last_successful_read
    body = json.loads(_IDLE_JSON)
    body["statusLavatrice"]["padding"] = "x" * 70_000
    aioclient_mock.get(_STATUS_URL, json=body)
    await coordinator.async_refresh()
    assert not coordinator.status_fresh
    assert coordinator.last_successful_read == confirmed


async def test_oversized_write_ack_never_reports_success(hass, aioclient_mock):
    entry, _, _, _ = await machine(hass, aioclient_mock, MachMd="2", PrPh="2")
    button = _get_state(hass, "button", c.UNIQUE_ID_WASH_STOP_BUTTON, entry.entry_id)
    aioclient_mock.get(
        _WRITE_URL, json={"response": "SUCCESS", "padding": "x" * 70_000}
    )
    with pytest.raises(HomeAssistantError, match="command not confirmed"):
        await hass.services.async_call(
            "button", "press", {"entity_id": button.entity_id}, blocking=True
        )
    assert len(_writes(aioclient_mock)) == 1


@pytest.mark.parametrize(
    ("wash", "dry", "attributes", "expected"),
    [
        ("117", "unknown", {}, (117, None, None, None)),
        ("unknown", "5", {"cotton_cycles": 2, "synthetic_cycles": 3}, (None, 5, 2, 3)),
        (
            "117",
            "5",
            {"cotton_cycles": "invalid", "synthetic_cycles": 3},
            (117, 5, None, 3),
        ),
        ("117", "5", {"cotton_cycles": 8, "synthetic_cycles": 3}, (117, 5, None, None)),
    ],
)
async def test_restored_partial_counters_are_not_fabricated(
    hass, aioclient_mock, wash, dry, attributes, expected
):
    entry, _, _, _ = await machine(hass, aioclient_mock)
    for key, value, attrs in (
        (c.UNIQUE_ID_WASH_TOTAL_CYCLES, wash, {}),
        (c.UNIQUE_ID_WASH_DRY_TOTAL_CYCLES, dry, attributes),
    ):
        sensor = _get_state(hass, "sensor", key, entry.entry_id)
        hass.states.async_set(sensor.entity_id, value, attrs)
    restored = restore_last_known_statistics(hass, entry.entry_id)
    assert restored is not None
    assert (
        restored.total_cycles,
        restored.total_drying_cycles,
        restored.drying_cotton_cycles,
        restored.drying_synthetic_cycles,
    ) == expected


async def test_late_restore_keeps_counters_on_firmware_rejection(hass, aioclient_mock):
    restored = WashingMachineStatistics(117, 5, 2, 3)
    aioclient_mock.get(_PREPARE_URL, json={"response": "ERROR"})
    with patch(
        "custom_components.vz_candy._restore_last_known_statistics",
        side_effect=[None, restored],
    ):
        entry = await init_integration(
            hass, aioclient_mock, _IDLE_JSON, extra_config_data=_CBDO | _FULL_CONTROL
        )
    statistics = hass.data[c.DOMAIN][entry.entry_id][c.DATA_KEY_STATS_COORDINATOR]
    assert statistics.data == restored
    await statistics.async_refresh()
    assert statistics.data == restored
    assert statistics.statistics_stale
    assert statistics.statistics_prepare_rejected


async def test_transport_error_does_not_expose_underlying_url(hass, aioclient_mock):
    entry, _, _, _ = await machine(hass, aioclient_mock, MachMd="2", PrPh="2")
    button = _get_state(hass, "button", c.UNIQUE_ID_WASH_STOP_BUTTON, entry.entry_id)
    aioclient_mock.get(_WRITE_URL, exc=aiohttp.ClientConnectionError("private-canary"))
    with pytest.raises(HomeAssistantError, match="command not confirmed") as exc:
        await hass.services.async_call(
            "button", "press", {"entity_id": button.entity_id}, blocking=True
        )
    rendered = "".join(traceback.format_exception(exc.value))
    assert "private-canary" not in rendered
    assert len(_writes(aioclient_mock)) == 1


@pytest.mark.parametrize("unsupported", ["steam", "prewash"])
async def test_stale_options_cannot_start_unsupported_program(
    hass, aioclient_mock, unsupported
):
    cotton, rapid_program = deepcopy((_COTTON, _RAPID))
    cotton["program"]["command_parameters"].append(
        {"command_parameter": {"name": "available_options", "validation": "1"}}
    )
    for item in rapid_program["program"]["command_parameters"]:
        parameter = item["command_parameter"]
        if parameter["name"] == "maximum_spin_speed":
            parameter["validation"] = "1400"
        elif parameter["name"] == "maximum_temperature":
            parameter["validation"] = "40"
    entry = await _init_full_control_custom(
        hass,
        aioclient_mock,
        _IDLE_JSON,
        _CBDO | {c.CONF_KEY_PROGRAMS: [cotton, rapid_program]},
    )
    program = _get_state(
        hass, "select", c.UNIQUE_ID_WASH_PROGRAM_SELECT, entry.entry_id
    )
    rapid = next(option for option in program.attributes["options"] if "30" in option)
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": program.entity_id, "option": rapid},
        blocking=True,
    )
    await hass.async_block_till_done()
    uid = (
        c.UNIQUE_ID_WASH_STEAM_SWITCH
        if unsupported == "steam"
        else c.UNIQUE_ID_WASH_OPTION_PREWASH
    )
    option = _get_state(hass, "switch", uid, entry.entry_id)
    assert option.state == "unavailable"
    hass.states.async_set(option.entity_id, "on")
    start = _get_state(hass, "button", c.UNIQUE_ID_WASH_START_BUTTON, entry.entry_id)
    aioclient_mock.get(_WRITE_URL, json={"response": "SUCCESS"})
    with pytest.raises(HomeAssistantError, match="Unsupported program options"):
        await hass.services.async_call(
            "button", "press", {"entity_id": start.entity_id}, blocking=True
        )
    assert not _writes(aioclient_mock)


async def test_fixed_rapid_program_uses_catalog_defaults(hass, aioclient_mock):
    entry, _, _, _ = await machine(hass, aioclient_mock)
    program = _get_state(
        hass, "select", c.UNIQUE_ID_WASH_PROGRAM_SELECT, entry.entry_id
    )
    rapid = next(option for option in program.attributes["options"] if "30" in option)
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": program.entity_id, "option": rapid},
        blocking=True,
    )
    await hass.async_block_till_done()
    for key in (c.UNIQUE_ID_WASH_TEMP_SELECT, c.UNIQUE_ID_WASH_SPIN_SELECT):
        assert _get_state(hass, "select", key, entry.entry_id).state == "unavailable"
    start = _get_state(hass, "button", c.UNIQUE_ID_WASH_START_BUTTON, entry.entry_id)
    aioclient_mock.get(_WRITE_URL, json={"response": "SUCCESS"})
    await hass.services.async_call(
        "button", "press", {"entity_id": start.entity_id}, blocking=True
    )
    writes = _writes(aioclient_mock)
    assert len(writes) == 1
    assert writes[0][1].query["PrNm"] == "7"
    assert writes[0][1].query["StSt"] == "1"
    assert "TmpTgt" not in writes[0][1].query
    assert "SpdTgt" not in writes[0][1].query


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        (c.UNIQUE_ID_WASH_TEMP_SELECT, "40", "Invalid temperature"),
        (c.UNIQUE_ID_WASH_SPIN_SELECT, "1200", "Invalid spin"),
    ],
)
async def test_fixed_rapid_options_reject_stale_overrides(
    hass, aioclient_mock, key, value, message
):
    entry, _, _, _ = await machine(hass, aioclient_mock)
    program = _get_state(
        hass, "select", c.UNIQUE_ID_WASH_PROGRAM_SELECT, entry.entry_id
    )
    rapid = next(option for option in program.attributes["options"] if "30" in option)
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": program.entity_id, "option": rapid},
        blocking=True,
    )
    await hass.async_block_till_done()
    option = _get_state(hass, "select", key, entry.entry_id)
    assert option.state == "unavailable"
    hass.states.async_set(option.entity_id, value)
    start = _get_state(hass, "button", c.UNIQUE_ID_WASH_START_BUTTON, entry.entry_id)
    aioclient_mock.get(_WRITE_URL, json={"response": "SUCCESS"})
    with pytest.raises(HomeAssistantError, match=message):
        await hass.services.async_call(
            "button", "press", {"entity_id": start.entity_id}, blocking=True
        )
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize("base_supports_prewash", [False, True])
async def test_downloaded_recipe_checks_manual_options(
    hass, aioclient_mock, base_supports_prewash
):
    programs = deepcopy(wash_tests._PROGRAMS)
    if base_supports_prewash:
        programs[0]["program"]["command_parameters"].append(
            {"command_parameter": {"name": "available_options", "validation": "1"}}
        )
    with patch.object(wash_tests, "_PROGRAMS", programs):
        entry = await wash_tests._init_full_control_nfc_dualtech(
            hass, aioclient_mock, _IDLE_JSON, "3D_DUAL"
        )
    program = _get_state(
        hass, "select", c.UNIQUE_ID_WASH_PROGRAM_SELECT, entry.entry_id
    )
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": program.entity_id, "option": "Home Care - Bathrobe"},
        blocking=True,
    )
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    uid = c.UNIQUE_ID_WASH_OPTION_PREWASH.format(entry.entry_id)
    option_id = registry.async_get_entity_id("switch", c.DOMAIN, uid)
    if option_id is None:
        option_id = registry.async_get_or_create(
            "switch", c.DOMAIN, uid, config_entry=entry
        ).entity_id
    hass.states.async_set(option_id, "on")
    start = _get_state(hass, "button", c.UNIQUE_ID_WASH_START_BUTTON, entry.entry_id)
    aioclient_mock.get(_WRITE_URL, json={"response": "SUCCESS"})
    if base_supports_prewash:
        await hass.services.async_call(
            "button", "press", {"entity_id": start.entity_id}, blocking=True
        )
        writes = _writes(aioclient_mock)
        assert len(writes) == 1
        assert writes[0][1].query["OptMsk"] == "17"
        assert writes[0][1].query["RecipeId"] == "D_56"
    else:
        with pytest.raises(HomeAssistantError, match="Unsupported program options"):
            await hass.services.async_call(
                "button", "press", {"entity_id": start.entity_id}, blocking=True
            )
        assert not _writes(aioclient_mock)
