from __future__ import annotations

import copy
import datetime as dt
import json
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.const import CONF_IP_ADDRESS, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.vz_candy import CONF_KEY_USE_ENCRYPTION, DOMAIN
from custom_components.vz_candy.client.model import (
    DownloadableProgram,
    WashingMachineStatus,
)
from custom_components.vz_candy.const import (
    CONF_KEY_DEVICE_MODEL,
    CONF_KEY_DOWNLOADABLE_PROGRAMS,
    CONF_KEY_INTERFACE_TYPE,
    CONF_KEY_IS_WASHER_DRYER,
    CONF_KEY_MODE,
    CONF_KEY_PROGRAMS,
    DATA_KEY_CLIENT,
    DATA_KEY_COORDINATOR,
    DRY_TARGET_30_MIN,
    DRY_TARGET_60_MIN,
    DRY_TARGET_90_MIN,
    DRY_TARGET_120_MIN,
    DRY_TARGET_CUPBOARD_DRY,
    DRY_TARGET_EXTRA_DRY,
    DRY_TARGET_IRON_DRY,
    DRY_TARGET_NO_DRY,
    DRY_TARGET_OPTIONS_ONLY_DRY,
    MODE_FULL_CONTROL,
    PROGRAM_TYPE_DRYING,
    PROGRAM_TYPE_WASH_AND_DRY,
    PROGRAM_TYPE_WASHING,
    UNIQUE_ID_WASH_DELAY,
    UNIQUE_ID_WASH_DELAY_NUMBER,
    UNIQUE_ID_WASH_DRY_SELECT,
    UNIQUE_ID_WASH_ESTIMATED_DURATION,
    UNIQUE_ID_WASH_NFC_SWITCH,
    UNIQUE_ID_WASH_OPTION_GOODNIGHT,
    UNIQUE_ID_WASH_OPTION_HYGIENE,
    UNIQUE_ID_WASH_OPTION_PREWASH,
    UNIQUE_ID_WASH_OPTION_RINSE_1,
    UNIQUE_ID_WASH_PROGRAM_DESCRIPTION,
    UNIQUE_ID_WASH_PROGRAM_SELECT,
    UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT,
    UNIQUE_ID_WASH_SCHEDULED_FINISH,
    UNIQUE_ID_WASH_SCHEDULED_START,
    UNIQUE_ID_WASH_SOIL_SELECT,
    UNIQUE_ID_WASH_SPIN_SELECT,
    UNIQUE_ID_WASH_START_BUTTON,
    UNIQUE_ID_WASH_STEAM_SWITCH,
    UNIQUE_ID_WASH_TEMP_SELECT,
)
from custom_components.vz_candy.select import CandyWashProgramDescriptionSensor

from .common import TEST_IP

_COTTON = {
    "program": {
        "position": 1,
        "name": "DUAL_WM_WD_PROGRAM_NAME_RESISTANT_COTTONS",
        "command_parameters": [
            {"command_parameter": {"name": "selector_position", "validation": "1"}},
            {"command_parameter": {"name": "pr_code", "validation": "136"}},
            {"command_parameter": {"name": "maximum_temperature", "validation": "90"}},
            {"command_parameter": {"name": "default_temperature", "validation": "40"}},
            {"command_parameter": {"name": "maximum_spin_speed", "validation": "1400"}},
            {"command_parameter": {"name": "default_spin_speed", "validation": "800"}},
            {"command_parameter": {"name": "minimum_soil_level", "validation": "1"}},
            {"command_parameter": {"name": "maximum_soil_level", "validation": "3"}},
            {"command_parameter": {"name": "default_soil_level", "validation": "2"}},
            {"command_parameter": {"name": "steam", "validation": "5"}},
            {"command_parameter": {"name": "steam_type", "validation": "C"}},
            {"command_parameter": {"name": "default_duration", "validation": "90"}},
            {
                "command_parameter": {
                    "name": "remaining_time_soil_max",
                    "validation": "120",
                }
            },
            {
                "command_parameter": {
                    "name": "remaining_time_soil_medium",
                    "validation": "90",
                }
            },
            {
                "command_parameter": {
                    "name": "remaining_time_soil_min",
                    "validation": "60",
                }
            },
        ],
    }
}

_RAPID = {
    "program": {
        "position": 8,
        "name": "DUAL_WM_WD_PROGRAM_NAME_RAPID_30_MIN",
        "command_parameters": [
            {"command_parameter": {"name": "selector_position", "validation": "7"}},
            {"command_parameter": {"name": "pr_code", "validation": "71"}},
            {"command_parameter": {"name": "maximum_temperature", "validation": "255"}},
            {"command_parameter": {"name": "default_temperature", "validation": "30"}},
            {"command_parameter": {"name": "maximum_spin_speed", "validation": "255"}},
            {"command_parameter": {"name": "default_spin_speed", "validation": "800"}},
            {"command_parameter": {"name": "minimum_soil_level", "validation": "2"}},
            {"command_parameter": {"name": "maximum_soil_level", "validation": "2"}},
            {"command_parameter": {"name": "default_soil_level", "validation": "9"}},
            {"command_parameter": {"name": "steam", "validation": "0"}},
            {"command_parameter": {"name": "default_duration", "validation": "30"}},
            {
                "command_parameter": {
                    "name": "remaining_time_soil_max",
                    "validation": "0",
                }
            },
            {
                "command_parameter": {
                    "name": "remaining_time_soil_medium",
                    "validation": "0",
                }
            },
            {
                "command_parameter": {
                    "name": "remaining_time_soil_min",
                    "validation": "0",
                }
            },
        ],
    }
}

_RAPID_44 = {
    "program": {
        "position": 9,
        "name": "DUAL_WM_WD_PROGRAM_NAME_RAPID_44_MIN",
        "command_parameters": [
            {"command_parameter": {"name": "selector_position", "validation": "7"}},
            {"command_parameter": {"name": "pr_code", "validation": "103"}},
            {"command_parameter": {"name": "maximum_temperature", "validation": "255"}},
            {"command_parameter": {"name": "default_temperature", "validation": "40"}},
            {"command_parameter": {"name": "maximum_spin_speed", "validation": "255"}},
            {"command_parameter": {"name": "default_spin_speed", "validation": "800"}},
            {"command_parameter": {"name": "minimum_soil_level", "validation": "3"}},
            {"command_parameter": {"name": "maximum_soil_level", "validation": "3"}},
            {"command_parameter": {"name": "default_soil_level", "validation": "9"}},
            {"command_parameter": {"name": "steam", "validation": "0"}},
            {"command_parameter": {"name": "default_duration", "validation": "44"}},
            {
                "command_parameter": {
                    "name": "remaining_time_soil_max",
                    "validation": "0",
                }
            },
            {
                "command_parameter": {
                    "name": "remaining_time_soil_medium",
                    "validation": "0",
                }
            },
            {
                "command_parameter": {
                    "name": "remaining_time_soil_min",
                    "validation": "0",
                }
            },
        ],
    }
}

_PROGRAMS = [_COTTON, _RAPID, _RAPID_44]


_IDLE_JSON = """{
  "statusLavatrice": {
    "WiFiStatus": "1", "Err": "0", "MachMd": "1", "Pr": "1", "PrPh": "0",
    "PrCode": "136", "SLevel": "0", "Temp": "40", "SpinSp": "8",
    "DelVal": "0", "RemTime": "0", "FillR": "0", "CheckUpState": "0"
  }
}"""

_RUNNING_JSON = """{
  "statusLavatrice": {
    "WiFiStatus": "1", "Err": "0", "MachMd": "2", "Pr": "1", "PrPh": "2",
    "PrCode": "136", "SLevel": "0", "Temp": "40", "SpinSp": "8",
    "DelVal": "0", "RemTime": "1800", "FillR": "50", "CheckUpState": "0"
  }
}"""


_FINISHED1_JSON = """{
  "statusLavatrice": {
    "WiFiStatus": "1", "Err": "0", "MachMd": "7", "Pr": "1", "PrPh": "6",
    "PrCode": "136", "SLevel": "0", "Temp": "40", "SpinSp": "8",
    "DelVal": "0", "RemTime": "0", "FillR": "0", "CheckUpState": "0"
  }
}"""

_FINISHED2_JSON = """{
  "statusLavatrice": {
    "WiFiStatus": "1", "Err": "0", "MachMd": "8", "Pr": "1", "PrPh": "6",
    "PrCode": "136", "SLevel": "0", "Temp": "40", "SpinSp": "8",
    "DelVal": "0", "RemTime": "0", "FillR": "0", "CheckUpState": "0"
  }
}"""

_STATS_OK = (
    '{"statusCounters": {"Temp0to30": "318", "Temp40": "70", "Temp60to90": "0"}}'
)


def _add_stats_mocks(aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(
        f"http://{TEST_IP}/http-prepareStatistics.json?encrypted=0",
        text='{"response":"SUCCESS"}',
    )
    aioclient_mock.get(
        f"http://{TEST_IP}/http-getStatistics.json?encrypted=0",
        text=_STATS_OK,
    )


async def _init_full_control(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status_json: str
) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-full-control",
        data={
            "device_model": "CBDO485TWME/1-S",
            "interface_type": "3D_DUAL",
            "is_washer_dryer": True,
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_PROGRAMS: _PROGRAMS,
        },
    )
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json?encrypted=0", text=status_json)
    _add_stats_mocks(aioclient_mock)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _init_full_control_custom(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    status_json: str,
    extra_data: dict,
) -> MockConfigEntry:
    data = {
        "device_model": "CBDO485TWME/1-S",
        "interface_type": "3D_DUAL",
        "is_washer_dryer": True,
        CONF_IP_ADDRESS: TEST_IP,
        CONF_KEY_USE_ENCRYPTION: False,
        CONF_PASSWORD: "",
        CONF_KEY_MODE: MODE_FULL_CONTROL,
        CONF_KEY_PROGRAMS: _PROGRAMS,
    }
    data.update(extra_data)
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-full-control",
        data=data,
    )
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json?encrypted=0", text=status_json)
    _add_stats_mocks(aioclient_mock)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _state(hass: HomeAssistant, entry: MockConfigEntry, platform: str, uid_tpl: str):
    """Look up an entity by unique_id template and return its state."""
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        platform, DOMAIN, uid_tpl.format(entry.entry_id)
    )
    if entity_id is None:
        return None
    return hass.states.get(entity_id)


async def test_temp_select_available_for_cotton_idle(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control(hass, aioclient_mock, _IDLE_JSON)
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_TEMP_SELECT)
    assert state is not None
    assert state.state not in ("unavailable", "unknown")
    assert "90" in state.attributes["options"]
    assert "0" in state.attributes["options"]


async def test_temp_select_unavailable_for_rapid_idle(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    rapid_idle = _IDLE_JSON.replace('"Pr": "1"', '"Pr": "7"').replace(
        '"PrCode": "136"', '"PrCode": "71"'
    )
    entry = await _init_full_control(hass, aioclient_mock, rapid_idle)
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_TEMP_SELECT)
    assert state is not None
    assert state.state == "unavailable"


async def test_temp_select_unavailable_when_running(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control(hass, aioclient_mock, _RUNNING_JSON)
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_TEMP_SELECT)
    assert state is not None
    assert state.state == "unavailable"


async def test_spin_select_available_for_cotton_idle(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control(hass, aioclient_mock, _IDLE_JSON)
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_SPIN_SELECT)
    assert state is not None
    assert state.state not in ("unavailable", "unknown")
    assert state.attributes["options"] == [
        "0",
        "400",
        "600",
        "800",
        "1000",
        "1200",
        "1400",
    ]


async def test_spin_select_special_catalog_speeds(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Verify special catalog speeds (1300/1500) are included only when in catalog."""
    prog_1300 = {
        "program": {
            "position": 1,
            "name": "COTTONS_1300",
            "command_parameters": [
                {"command_parameter": {"name": "selector_position", "validation": "1"}},
                {
                    "command_parameter": {
                        "name": "maximum_spin_speed",
                        "validation": "1300",
                    }
                },
                {
                    "command_parameter": {
                        "name": "default_spin_speed",
                        "validation": "1300",
                    }
                },
            ],
        }
    }
    entry = await _init_full_control_custom(
        hass, aioclient_mock, _IDLE_JSON, {CONF_KEY_PROGRAMS: [prog_1300]}
    )
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_SPIN_SELECT)
    assert state is not None
    assert state.attributes["options"] == [
        "0",
        "400",
        "600",
        "800",
        "1000",
        "1200",
        "1300",
    ]


async def test_spin_select_unavailable_when_running(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control(hass, aioclient_mock, _RUNNING_JSON)
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_SPIN_SELECT)
    assert state is not None
    assert state.state == "unavailable"


async def test_soil_select_available_for_cotton_idle(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control(hass, aioclient_mock, _IDLE_JSON)
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_SOIL_SELECT)
    assert state is not None
    assert state.state not in ("unavailable", "unknown")
    assert state.attributes["options"] == ["low", "normal", "high"]


async def test_soil_select_reflects_device_slevel(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    # SLevel=1 in the fixture, Cotton default_soil_level=2 — they differ, so the fallback
    # must read the live device value, not the program default.
    slevel_idle = _IDLE_JSON.replace('"SLevel": "0"', '"SLevel": "1"')
    entry = await _init_full_control(hass, aioclient_mock, slevel_idle)
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_SOIL_SELECT)
    assert state is not None
    assert state.state == "low"


async def test_soil_select_unavailable_for_rapid_idle(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    rapid_idle = _IDLE_JSON.replace('"Pr": "1"', '"Pr": "7"').replace(
        '"PrCode": "136"', '"PrCode": "71"'
    )
    entry = await _init_full_control(hass, aioclient_mock, rapid_idle)
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_SOIL_SELECT)
    assert state is not None
    assert state.state == "unavailable"


async def test_soil_select_unavailable_when_running(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control(hass, aioclient_mock, _RUNNING_JSON)
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_SOIL_SELECT)
    assert state is not None
    assert state.state == "unavailable"


@pytest.mark.parametrize("status_json", [_FINISHED1_JSON, _FINISHED2_JSON])
async def test_steam_switch_available_when_finished(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status_json: str
):
    entry = await _init_full_control(hass, aioclient_mock, status_json)
    steam_state = _state(hass, entry, "switch", UNIQUE_ID_WASH_STEAM_SWITCH)
    assert steam_state is not None
    assert steam_state.state not in ("unavailable", "unknown")


async def test_steam_switch_available_for_cotton_idle(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control(hass, aioclient_mock, _IDLE_JSON)
    state = _state(hass, entry, "switch", UNIQUE_ID_WASH_STEAM_SWITCH)
    assert state is not None
    assert state.state not in ("unavailable", "unknown")


async def test_steam_switch_unavailable_for_rapid_idle(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    rapid_idle = _IDLE_JSON.replace('"Pr": "1"', '"Pr": "7"').replace(
        '"PrCode": "136"', '"PrCode": "71"'
    )
    entry = await _init_full_control(hass, aioclient_mock, rapid_idle)
    state = _state(hass, entry, "switch", UNIQUE_ID_WASH_STEAM_SWITCH)
    assert state is not None
    assert state.state == "unavailable"


async def test_steam_switch_unavailable_when_running(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control(hass, aioclient_mock, _RUNNING_JSON)
    state = _state(hass, entry, "switch", UNIQUE_ID_WASH_STEAM_SWITCH)
    assert state is not None
    assert state.state == "unavailable"


async def test_estimated_duration_cotton_default_soil(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    # SLevel=0 is outside Cotton's range [1,3], falls back to default_soil_level=2 → medium=90
    entry = await _init_full_control(hass, aioclient_mock, _IDLE_JSON)
    state = _state(hass, entry, "sensor", UNIQUE_ID_WASH_ESTIMATED_DURATION)
    assert state is not None
    assert state.state == "90"


async def test_estimated_duration_cotton_heavy_soil(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    # SLevel=3 → duration_soil_max = 120
    slevel3 = _IDLE_JSON.replace('"SLevel": "0"', '"SLevel": "3"')
    entry = await _init_full_control(hass, aioclient_mock, slevel3)
    state = _state(hass, entry, "sensor", UNIQUE_ID_WASH_ESTIMATED_DURATION)
    assert state is not None
    assert state.state == "120"


async def test_estimated_duration_cotton_light_soil(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    # SLevel=1 → duration_soil_min = 60
    slevel1 = _IDLE_JSON.replace('"SLevel": "0"', '"SLevel": "1"')
    entry = await _init_full_control(hass, aioclient_mock, slevel1)
    state = _state(hass, entry, "sensor", UNIQUE_ID_WASH_ESTIMATED_DURATION)
    assert state is not None
    assert state.state == "60"


async def test_estimated_duration_steam_off_no_change(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    # Steam switch off (default) → base duration unchanged (default soil=2 → medium=90)
    entry = await _init_full_control(hass, aioclient_mock, _IDLE_JSON)
    state = _state(hass, entry, "sensor", UNIQUE_ID_WASH_ESTIMATED_DURATION)
    assert state is not None
    assert state.state == "90"


async def test_estimated_duration_steam_on_adds_offset_default_soil(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    # Cotton steam_type=C, steam switch on, default soil=2 → medium=90 + 37 = 127
    entry = await _init_full_control(hass, aioclient_mock, _IDLE_JSON)
    registry = er.async_get(hass)
    steam_eid = registry.async_get_entity_id(
        "switch", DOMAIN, UNIQUE_ID_WASH_STEAM_SWITCH.format(entry.entry_id)
    )
    assert steam_eid is not None
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": steam_eid}, blocking=True
    )
    # Force the duration sensor to re-render by triggering a coordinator update.
    # The steam subscription may not have been set up yet if the switch platform
    # registered after the sensor's deferred _subscribe_steam task ran.
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
    coordinator.async_set_updated_data(coordinator.data)
    await hass.async_block_till_done()
    state = _state(hass, entry, "sensor", UNIQUE_ID_WASH_ESTIMATED_DURATION)
    assert state is not None
    assert state.state == "127"


async def test_estimated_duration_steam_on_adds_offset_heavy_soil(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    # Cotton steam_type=C, steam on, SLevel=3 → max=120 + 37 = 157
    slevel3 = _IDLE_JSON.replace('"SLevel": "0"', '"SLevel": "3"')
    entry = await _init_full_control(hass, aioclient_mock, slevel3)
    registry = er.async_get(hass)
    steam_eid = registry.async_get_entity_id(
        "switch", DOMAIN, UNIQUE_ID_WASH_STEAM_SWITCH.format(entry.entry_id)
    )
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": steam_eid}, blocking=True
    )
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
    coordinator.async_set_updated_data(coordinator.data)
    await hass.async_block_till_done()
    state = _state(hass, entry, "sensor", UNIQUE_ID_WASH_ESTIMATED_DURATION)
    assert state is not None
    assert state.state == "157"


async def test_estimated_duration_steam_on_adds_offset_light_soil(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    # Cotton steam_type=C, steam on, SLevel=1 → min=60 + 37 = 97
    slevel1 = _IDLE_JSON.replace('"SLevel": "0"', '"SLevel": "1"')
    entry = await _init_full_control(hass, aioclient_mock, slevel1)
    registry = er.async_get(hass)
    steam_eid = registry.async_get_entity_id(
        "switch", DOMAIN, UNIQUE_ID_WASH_STEAM_SWITCH.format(entry.entry_id)
    )
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": steam_eid}, blocking=True
    )
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
    coordinator.async_set_updated_data(coordinator.data)
    await hass.async_block_till_done()
    state = _state(hass, entry, "sensor", UNIQUE_ID_WASH_ESTIMATED_DURATION)
    assert state is not None
    assert state.state == "97"


async def test_estimated_duration_prewash_adds_standard_delta(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    # Cotton steam_type=C, default soil=2 (medium=90). Prewash adds +20 -> 110 min.
    entry = await _init_full_control_with_options(hass, aioclient_mock, _IDLE_JSON)
    registry = er.async_get(hass)
    prewash_eid = registry.async_get_entity_id(
        "switch", DOMAIN, UNIQUE_ID_WASH_OPTION_PREWASH.format(entry.entry_id)
    )
    assert prewash_eid is not None
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": prewash_eid}, blocking=True
    )
    await hass.async_block_till_done()
    state = _state(hass, entry, "sensor", UNIQUE_ID_WASH_ESTIMATED_DURATION)
    assert state is not None
    assert state.state == "110"


async def test_estimated_duration_extra_rinse_adds_standard_delta(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    # Cotton steam_type=C, default soil=2 (medium=90). Extra rinse 1 adds +10 -> 100 min.
    entry = await _init_full_control_with_options(hass, aioclient_mock, _IDLE_JSON)
    registry = er.async_get(hass)
    rinse1_eid = registry.async_get_entity_id(
        "switch", DOMAIN, UNIQUE_ID_WASH_OPTION_RINSE_1.format(entry.entry_id)
    )
    assert rinse1_eid is not None
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": rinse1_eid}, blocking=True
    )
    await hass.async_block_till_done()
    state = _state(hass, entry, "sensor", UNIQUE_ID_WASH_ESTIMATED_DURATION)
    assert state is not None
    assert state.state == "100"


async def test_estimated_duration_prewash_and_rinse_combined(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    # Cotton steam_type=C, default soil=2 (medium=90) + Prewash (+20) + Rinse1 (+10) -> 120 min.
    entry = await _init_full_control_with_options(hass, aioclient_mock, _IDLE_JSON)
    registry = er.async_get(hass)
    prewash_eid = registry.async_get_entity_id(
        "switch", DOMAIN, UNIQUE_ID_WASH_OPTION_PREWASH.format(entry.entry_id)
    )
    rinse1_eid = registry.async_get_entity_id(
        "switch", DOMAIN, UNIQUE_ID_WASH_OPTION_RINSE_1.format(entry.entry_id)
    )
    assert prewash_eid is not None
    assert rinse1_eid is not None
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": prewash_eid}, blocking=True
    )
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": rinse1_eid}, blocking=True
    )
    await hass.async_block_till_done()
    state = _state(hass, entry, "sensor", UNIQUE_ID_WASH_ESTIMATED_DURATION)
    assert state is not None
    assert state.state == "120"


_IDLE_DELAY_JSON = """{
  "statusLavatrice": {
    "WiFiStatus": "1", "Err": "0", "MachMd": "1", "Pr": "1", "PrPh": "0",
    "PrCode": "136", "SLevel": "2", "Temp": "40", "SpinSp": "8",
    "DelVal": "60", "RemTime": "0", "FillR": "0", "CheckUpState": "0"
  }
}"""


async def test_cbdo_programmed_delay_anchors_start_and_uses_reported_duration(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, freezer
) -> None:
    """Keep the original start across polls and reset it after cancellation."""
    freezer.move_to("2026-12-23T10:46:00+00:00")
    programmed = json.loads(_IDLE_JSON)
    programmed["statusLavatrice"].update(
        MachMd="5", DelVal="2", RemTime="129", DryT="3"
    )
    entry = await _init_full_control_custom(
        hass,
        aioclient_mock,
        json.dumps(programmed),
        {
            CONF_KEY_DEVICE_MODEL: "CBDO485TWME/1-S",
            CONF_KEY_INTERFACE_TYPE: "3D_DUAL",
        },
    )
    entry_data = hass.data[DOMAIN][entry.entry_id]
    coordinator = entry_data[DATA_KEY_COORDINATOR]
    client = entry_data[DATA_KEY_CLIENT]

    def assert_schedule(start: str, duration: str, finish: str) -> None:
        for unique_id, expected in (
            (UNIQUE_ID_WASH_SCHEDULED_START, start),
            (UNIQUE_ID_WASH_ESTIMATED_DURATION, duration),
            (UNIQUE_ID_WASH_SCHEDULED_FINISH, finish),
        ):
            state = _state(hass, entry, "sensor", unique_id)
            assert state is not None
            assert state.state == expected

    delay = _state(hass, entry, "sensor", UNIQUE_ID_WASH_DELAY)
    assert delay is not None
    assert delay.state == "120"
    assert_schedule("2026-12-23T12:46:00+00:00", "129", "2026-12-23T14:55:00+00:00")

    with patch.object(client, "fetch_raw_status", return_value=programmed):
        freezer.move_to("2026-12-23T10:47:00+00:00")
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    assert_schedule("2026-12-23T12:46:00+00:00", "129", "2026-12-23T14:55:00+00:00")

    with patch.object(client, "status", side_effect=TimeoutError):
        freezer.move_to("2026-12-23T11:05:00+00:00")
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    assert not coordinator.status_confirmed
    assert_schedule("2026-12-23T12:46:00+00:00", "129", "2026-12-23T14:55:00+00:00")

    countdown = copy.deepcopy(programmed)
    countdown["statusLavatrice"].update(DelVal="1", RemTime="131")
    with patch.object(client, "fetch_raw_status", return_value=countdown):
        freezer.move_to("2026-12-23T11:50:00+00:00")
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    assert_schedule("2026-12-23T12:46:00+00:00", "131", "2026-12-23T14:57:00+00:00")

    cancelled = json.loads(_IDLE_JSON)
    cancelled["statusLavatrice"]["DelVal"] = "255"
    with patch.object(client, "fetch_raw_status", return_value=cancelled):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    delay = _state(hass, entry, "sensor", UNIQUE_ID_WASH_DELAY)
    assert delay is not None
    assert delay.state == "0"
    start = _state(hass, entry, "sensor", UNIQUE_ID_WASH_SCHEDULED_START)
    assert start is not None
    assert start.state == "unavailable"

    with patch.object(client, "fetch_raw_status", return_value=programmed):
        freezer.move_to("2026-12-23T11:52:00+00:00")
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    assert_schedule("2026-12-23T13:52:00+00:00", "129", "2026-12-23T16:01:00+00:00")


async def test_cbdo_programmed_delay_waits_for_reported_delay_and_duration(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, freezer
) -> None:
    """Use only the firmware timetable after confirmation, even with a local selection."""
    freezer.move_to("2026-12-23T10:46:00+00:00")
    entry = await _init_full_control_custom(
        hass,
        aioclient_mock,
        _IDLE_JSON,
        {
            CONF_KEY_DEVICE_MODEL: "CBDO485TWME/1-S",
            CONF_KEY_INTERFACE_TYPE: "3D_DUAL",
        },
    )
    delay_entity_id = er.async_get(hass).async_get_entity_id(
        "number", DOMAIN, UNIQUE_ID_WASH_DELAY_NUMBER.format(entry.entry_id)
    )
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": delay_entity_id, "value": 60},
        blocking=True,
    )
    entry_data = hass.data[DOMAIN][entry.entry_id]
    coordinator = entry_data[DATA_KEY_COORDINATOR]
    client = entry_data[DATA_KEY_CLIENT]
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    preview = _state(hass, entry, "sensor", UNIQUE_ID_WASH_SCHEDULED_START)
    assert preview is not None
    assert preview.state == "2026-12-23T11:46:00+00:00"

    programmed = json.loads(_IDLE_JSON)
    programmed["statusLavatrice"].update(MachMd="5", DelVal="0", RemTime="0")
    with patch.object(client, "fetch_raw_status", return_value=programmed):
        await coordinator.async_refresh()
        await hass.async_block_till_done()

    for unique_id, expected in (
        (UNIQUE_ID_WASH_SCHEDULED_START, "unavailable"),
        (UNIQUE_ID_WASH_ESTIMATED_DURATION, "unknown"),
        (UNIQUE_ID_WASH_SCHEDULED_FINISH, "unavailable"),
    ):
        state = _state(hass, entry, "sensor", unique_id)
        assert state is not None
        assert state.state == expected

    programmed["statusLavatrice"].update(DelVal="2", RemTime="129")
    with patch.object(client, "fetch_raw_status", return_value=programmed):
        freezer.move_to("2026-12-23T10:47:00+00:00")
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    for unique_id, expected in (
        (UNIQUE_ID_WASH_SCHEDULED_START, "2026-12-23T12:47:00+00:00"),
        (UNIQUE_ID_WASH_ESTIMATED_DURATION, "129"),
        (UNIQUE_ID_WASH_SCHEDULED_FINISH, "2026-12-23T14:56:00+00:00"),
    ):
        state = _state(hass, entry, "sensor", unique_id)
        assert state is not None
        assert state.state == expected


async def test_scheduled_finish_idle_with_delay_and_duration(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    # Cotton/normal soil → estimated_duration=90; user sets delay to 60 → finish in 150min
    entry = await _init_full_control(hass, aioclient_mock, _IDLE_DELAY_JSON)

    # Simulate the user having set the delay slider to 60 min
    registry = er.async_get(hass)
    delay_eid = registry.async_get_entity_id(
        "number", DOMAIN, UNIQUE_ID_WASH_DELAY_NUMBER.format(entry.entry_id)
    )
    assert delay_eid is not None
    await hass.services.async_call(
        "number", "set_value", {"entity_id": delay_eid, "value": 60}, blocking=True
    )

    fixed_now = dt.datetime(2025, 1, 1, 12, 0, 0, tzinfo=dt.UTC)
    with patch("homeassistant.util.dt.now", return_value=fixed_now):
        hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR].async_set_updated_data(
            hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR].data
        )
        await hass.async_block_till_done()
        state = _state(hass, entry, "sensor", UNIQUE_ID_WASH_SCHEDULED_FINISH)
    assert state is not None
    assert state.state not in ("unavailable", "unknown")
    # 60min delay + 90min duration = 150min → 14:30
    assert "2025-01-01T14:30:00" in state.state


_NFC_BATHROBE = DownloadableProgram(
    position=56,
    name="DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_BATHROBE",
    parent=1,  # Output 1 → RESISTANT_COTTONS
    temperature=40,
    spin_speed=1000,
    soil_level=2,
    options=16,
    steam=0,
    translations={"en": "Bathrobe"},
    category_translations={"en": "Home Care"},
    description_translations={"en": "Wash your bathrobe."},
)

_NFC_NEW_CLOTHES = DownloadableProgram(
    position=33,
    name="DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_NEW_CLOTHES",
    parent=6,
    temperature=20,
    spin_speed=1000,
    soil_level=2,
    options=0,
    steam=0,
    translations={"en": "New Clothes"},
    category_translations={"en": "Special"},
    description_translations={"en": "Wash new clothes."},
)

_NFC_GYM_FIT = DownloadableProgram(
    position=37,
    name="DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_GYM_FIT",
    parent=7,
    temperature=30,
    spin_speed=1000,
    soil_level=0,
    options=0,
    steam=0,
    translations={"en": "Gym Fit - Fitness"},
    category_translations={"en": "Special"},
    description_translations={"en": "Wash gym and fitness clothes."},
)

_NFC_TABLECLOTHS = DownloadableProgram(
    position=58,
    name="DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_TABLECLOTHS",
    parent=1,
    temperature=60,
    spin_speed=1000,
    soil_level=3,
    options=0,
    steam=0,
    translations={"en": "Tablecloths"},
    category_translations={"en": "Home Care"},
    description_translations={"en": "Wash tablecloths."},
)

_NFC_PROGRAMS = [_NFC_BATHROBE, _NFC_NEW_CLOTHES, _NFC_GYM_FIT, _NFC_TABLECLOTHS]


async def _init_full_control_nfc(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status_json: str
) -> MockConfigEntry:
    """Init Full Control with NFC switch turned on and NFC test programs."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-full-control-nfc",
        data={
            "device_model": "CBDO485TWME/1-S",
            "interface_type": "3D_DUAL",
            "is_washer_dryer": True,
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_PROGRAMS: _PROGRAMS,
            CONF_KEY_DOWNLOADABLE_PROGRAMS: [],
        },
    )
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json?encrypted=0", text=status_json)
    _add_stats_mocks(aioclient_mock)
    entry.add_to_hass(hass)
    with (
        patch(
            "custom_components.vz_candy.select.load_downloadable_programs",
            return_value=_NFC_PROGRAMS,
        ),
        patch(
            "custom_components.vz_candy.button.load_downloadable_programs",
            return_value=_NFC_PROGRAMS,
        ),
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    # Turn the NFC switch on so special programs appear in the program selector
    registry = er.async_get(hass)
    nfc_switch_eid = registry.async_get_entity_id(
        "switch", DOMAIN, UNIQUE_ID_WASH_NFC_SWITCH.format(entry.entry_id)
    )
    assert nfc_switch_eid is not None
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": nfc_switch_eid}, blocking=True
    )
    await hass.async_block_till_done()

    return entry


async def test_nfc_program_options_appear_in_select(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control_nfc(hass, aioclient_mock, _IDLE_JSON)
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_PROGRAM_SELECT)
    assert state is not None
    options = state.attributes["options"]
    # Standard programs still present
    assert "Whites" in options
    assert "Rapid 30 Min." in options
    assert "Rapid 44 Min." in options
    # NFC programs appended with category prefix
    assert "Home Care - Bathrobe" in options
    assert "Home Care - Tablecloths" in options
    assert "Special - New Clothes" in options
    assert "Special - Gym Fit - Fitness" in options


async def test_nfc_description_sensor_seeded_from_running_special_program(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Test description sensor seeds downloadable program description from RecipeId."""
    running_special = _IDLE_JSON.replace(
        '"CheckUpState": "0"', '"CheckUpState": "0", "RecipeId": "D_33"'
    )
    entry = await _init_full_control_nfc(hass, aioclient_mock, running_special)
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_PROGRAM_DESCRIPTION)
    assert state is not None
    assert state.state == "Wash new clothes."


async def test_nfc_description_sensor_seeded_from_numeric_recipe_id(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Test description sensor seeds from numeric RecipeId string."""
    running_special = _IDLE_JSON.replace(
        '"CheckUpState": "0"', '"CheckUpState": "0", "RecipeId": "56"'
    )
    entry = await _init_full_control_nfc(hass, aioclient_mock, running_special)
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_PROGRAM_DESCRIPTION)
    assert state is not None
    assert state.state == "Wash your bathrobe."


async def test_nfc_description_sensor_seeded_fallback_unknown_recipe_id(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Test description sensor falls back to standard program for unknown RecipeId."""
    running_special = _IDLE_JSON.replace(
        '"CheckUpState": "0"', '"CheckUpState": "0", "RecipeId": "D_999"'
    )
    entry = await _init_full_control_nfc(hass, aioclient_mock, running_special)
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_PROGRAM_DESCRIPTION)
    assert state is not None
    assert state.state.startswith("This programme is developed")


async def test_nfc_description_sensor_updated_on_select(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Test description sensor updates when selecting an NFC program in dropdown."""
    entry = await _init_full_control_nfc(hass, aioclient_mock, _IDLE_JSON)
    registry = er.async_get(hass)
    program_eid = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_SELECT.format(entry.entry_id)
    )
    assert program_eid is not None

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": program_eid, "option": "Home Care - Bathrobe"},
        blocking=True,
    )
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_PROGRAM_DESCRIPTION)
    assert state is not None
    assert state.state == "Wash your bathrobe."

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": program_eid, "option": "Whites"},
        blocking=True,
    )
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_PROGRAM_DESCRIPTION)
    assert state is not None
    assert state.state.startswith("This programme is developed")


def test_nfc_description_sensor_seed_from_coordinator_none():
    """Description sensor handles coordinator update with None status without error."""
    mock_coord = MagicMock()
    mock_coord.data = None
    mock_entry = MagicMock()
    mock_entry.data = {}

    sensor = CandyWashProgramDescriptionSensor(mock_coord, mock_entry)
    sensor._seed_from_coordinator()
    assert sensor.native_value is None


async def test_nfc_program_options_absent_when_toggle_off(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    # NFC switch is off by default — special programs must not appear in the selector
    entry = await _init_full_control(hass, aioclient_mock, _IDLE_JSON)
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_PROGRAM_SELECT)
    assert state is not None
    options = state.attributes["options"]
    assert not any(" - " in opt for opt in options)


async def test_nfc_program_duration_attribute(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control_nfc(hass, aioclient_mock, _IDLE_JSON)
    registry = er.async_get(hass)
    program_eid = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_SELECT.format(entry.entry_id)
    )

    # Select Tablecloths (soil_level=3) — duration should be 120 (duration_soil_max), not default 90
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": program_eid, "option": "Home Care - Tablecloths"},
        blocking=True,
    )
    await hass.async_block_till_done()
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_PROGRAM_SELECT)
    assert state is not None
    assert state.attributes.get("duration_minutes") == 120
    sensor_state = _state(hass, entry, "sensor", UNIQUE_ID_WASH_ESTIMATED_DURATION)
    assert sensor_state is not None
    assert sensor_state.state == "120"

    # Select Bathrobe (soil_level=2) — duration should be 90 (duration_soil_medium)
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": program_eid, "option": "Home Care - Bathrobe"},
        blocking=True,
    )
    await hass.async_block_till_done()
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_PROGRAM_SELECT)
    assert state is not None
    assert state.attributes.get("duration_minutes") == 90
    sensor_state = _state(hass, entry, "sensor", UNIQUE_ID_WASH_ESTIMATED_DURATION)
    assert sensor_state is not None
    assert sensor_state.state == "90"

    # Select Gym Fit (soil_level=0) — falls back to base soil 3 duration 44
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": program_eid, "option": "Special - Gym Fit - Fitness"},
        blocking=True,
    )
    await hass.async_block_till_done()
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_PROGRAM_SELECT)
    assert state is not None
    assert state.attributes.get("duration_minutes") == 44
    sensor_state = _state(hass, entry, "sensor", UNIQUE_ID_WASH_ESTIMATED_DURATION)
    assert sensor_state is not None
    assert sensor_state.state == "44"

    # Switch to standard program — duration attribute should be absent
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": program_eid, "option": "Whites"},
        blocking=True,
    )
    await hass.async_block_till_done()
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_PROGRAM_SELECT)
    assert state is not None
    assert state.attributes.get("duration_minutes") is None


async def test_nfc_select_disables_sub_selects(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control_nfc(hass, aioclient_mock, _IDLE_JSON)
    registry = er.async_get(hass)
    program_eid = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_SELECT.format(entry.entry_id)
    )
    assert program_eid is not None

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": program_eid, "option": "Home Care - Bathrobe"},
        blocking=True,
    )

    assert _state(hass, entry, "select", UNIQUE_ID_WASH_TEMP_SELECT).state == "40"
    assert (
        _state(hass, entry, "select", UNIQUE_ID_WASH_SPIN_SELECT).state == "unavailable"
    )
    assert (
        _state(hass, entry, "select", UNIQUE_ID_WASH_SOIL_SELECT).state == "unavailable"
    )


async def test_standard_select_after_nfc_re_enables_sub_selects(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control_nfc(hass, aioclient_mock, _IDLE_JSON)
    registry = er.async_get(hass)
    program_eid = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_SELECT.format(entry.entry_id)
    )

    # First select an NFC program
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": program_eid, "option": "Home Care - Bathrobe"},
        blocking=True,
    )
    assert _state(hass, entry, "select", UNIQUE_ID_WASH_TEMP_SELECT).state == "40"

    # Then switch back to a standard program — sub-selects must re-enable
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": program_eid, "option": "Whites"},
        blocking=True,
    )
    assert (
        _state(hass, entry, "select", UNIQUE_ID_WASH_TEMP_SELECT).state != "unavailable"
    )
    assert (
        _state(hass, entry, "select", UNIQUE_ID_WASH_SPIN_SELECT).state != "unavailable"
    )
    assert (
        _state(hass, entry, "select", UNIQUE_ID_WASH_SOIL_SELECT).state != "unavailable"
    )


_COTTON_WITH_OPTIONS = {
    "program": {
        "position": 1,
        "name": "DUAL_WM_WD_PROGRAM_NAME_COTTON",
        "command_parameters": [
            {"command_parameter": {"name": "selector_position", "validation": "1"}},
            {"command_parameter": {"name": "pr_code", "validation": "136"}},
            {"command_parameter": {"name": "maximum_temperature", "validation": "90"}},
            {"command_parameter": {"name": "default_temperature", "validation": "40"}},
            {"command_parameter": {"name": "maximum_spin_speed", "validation": "1400"}},
            {"command_parameter": {"name": "default_spin_speed", "validation": "800"}},
            {"command_parameter": {"name": "minimum_soil_level", "validation": "1"}},
            {"command_parameter": {"name": "maximum_soil_level", "validation": "3"}},
            {"command_parameter": {"name": "default_soil_level", "validation": "2"}},
            {"command_parameter": {"name": "steam", "validation": "5"}},
            {"command_parameter": {"name": "steam_type", "validation": "C"}},
            {"command_parameter": {"name": "default_duration", "validation": "90"}},
            {
                "command_parameter": {
                    "name": "remaining_time_soil_max",
                    "validation": "120",
                }
            },
            {
                "command_parameter": {
                    "name": "remaining_time_soil_medium",
                    "validation": "90",
                }
            },
            {
                "command_parameter": {
                    "name": "remaining_time_soil_min",
                    "validation": "60",
                }
            },
            {"command_parameter": {"name": "available_options", "validation": "17"}},
        ],
    }
}

_PROGRAMS_WITH_OPTIONS = [_COTTON_WITH_OPTIONS, _RAPID]


async def _init_full_control_with_options(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status_json: str
) -> MockConfigEntry:
    """Init Full Control using the program catalog that includes available_options."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-full-control-options",
        data={
            "device_model": "CBDO485TWME/1-S",
            "interface_type": "3D_DUAL",
            "is_washer_dryer": True,
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_PROGRAMS: _PROGRAMS_WITH_OPTIONS,
        },
    )
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json?encrypted=0", text=status_json)
    _add_stats_mocks(aioclient_mock)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await hass.async_block_till_done()
    return entry


async def test_wash_option_prewash_registered(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control_with_options(hass, aioclient_mock, _IDLE_JSON)
    state = _state(hass, entry, "switch", UNIQUE_ID_WASH_OPTION_PREWASH)
    assert state is not None


async def test_wash_option_rinse1_registered(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control_with_options(hass, aioclient_mock, _IDLE_JSON)
    state = _state(hass, entry, "switch", UNIQUE_ID_WASH_OPTION_RINSE_1)
    assert state is not None


async def test_wash_option_not_registered_when_not_supported(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    # available_options=17 means neither hygiene(2) nor goodnight(8) are supported;
    # their switches must not be registered.
    entry = await _init_full_control_with_options(hass, aioclient_mock, _IDLE_JSON)
    registry = er.async_get(hass)
    assert (
        registry.async_get_entity_id(
            "switch", DOMAIN, UNIQUE_ID_WASH_OPTION_HYGIENE.format(entry.entry_id)
        )
        is None
    )
    assert (
        registry.async_get_entity_id(
            "switch", DOMAIN, UNIQUE_ID_WASH_OPTION_GOODNIGHT.format(entry.entry_id)
        )
        is None
    )


async def test_wash_option_available_cotton_idle(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control_with_options(hass, aioclient_mock, _IDLE_JSON)
    state = _state(hass, entry, "switch", UNIQUE_ID_WASH_OPTION_PREWASH)
    assert state is not None
    assert state.state not in ("unavailable", "unknown")


@pytest.mark.parametrize("status_json", [_FINISHED1_JSON, _FINISHED2_JSON])
async def test_wash_option_available_when_finished(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status_json: str
):
    entry = await _init_full_control_with_options(hass, aioclient_mock, status_json)
    state = _state(hass, entry, "switch", UNIQUE_ID_WASH_OPTION_PREWASH)
    assert state is not None
    assert state.state not in ("unavailable", "unknown")


async def test_wash_option_unavailable_when_running(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control_with_options(hass, aioclient_mock, _RUNNING_JSON)
    state = _state(hass, entry, "switch", UNIQUE_ID_WASH_OPTION_PREWASH)
    assert state is not None
    assert state.state == "unavailable"


async def test_wash_option_unavailable_when_program_unsupported(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    # Start with Rapid active: it has available_options=0, so prewash must be unavailable.
    rapid_idle = _IDLE_JSON.replace('"Pr": "1"', '"Pr": "7"').replace(
        '"PrCode": "136"', '"PrCode": "71"'
    )
    entry = await _init_full_control_with_options(hass, aioclient_mock, rapid_idle)
    state = _state(hass, entry, "switch", UNIQUE_ID_WASH_OPTION_PREWASH)
    assert state is not None
    assert state.state == "unavailable"


async def test_wash_option_turn_on_off(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control_with_options(hass, aioclient_mock, _IDLE_JSON)
    registry = er.async_get(hass)
    prewash_eid = registry.async_get_entity_id(
        "switch", DOMAIN, UNIQUE_ID_WASH_OPTION_PREWASH.format(entry.entry_id)
    )
    assert prewash_eid is not None

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": prewash_eid}, blocking=True
    )
    assert hass.states.get(prewash_eid).state == "on"

    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": prewash_eid}, blocking=True
    )
    assert hass.states.get(prewash_eid).state == "off"


async def test_steam_switch_turn_off(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Steam switch can be turned on and turned off."""
    entry = await _init_full_control(hass, aioclient_mock, _IDLE_JSON)
    registry = er.async_get(hass)
    steam_eid = registry.async_get_entity_id(
        "switch", DOMAIN, UNIQUE_ID_WASH_STEAM_SWITCH.format(entry.entry_id)
    )
    assert steam_eid is not None

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": steam_eid}, blocking=True
    )
    assert hass.states.get(steam_eid).state == "on"

    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": steam_eid}, blocking=True
    )
    assert hass.states.get(steam_eid).state == "off"


async def test_nfc_switch_turn_off(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """NFC special programs switch can be turned off."""
    entry = await _init_full_control_nfc(hass, aioclient_mock, _IDLE_JSON)
    registry = er.async_get(hass)
    nfc_eid = registry.async_get_entity_id(
        "switch", DOMAIN, UNIQUE_ID_WASH_NFC_SWITCH.format(entry.entry_id)
    )
    assert nfc_eid is not None
    assert hass.states.get(nfc_eid).state == "on"

    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": nfc_eid}, blocking=True
    )
    assert hass.states.get(nfc_eid).state == "off"


async def test_wash_option_switch_unavailable_when_coordinator_fails(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Wash option switch reports unavailable when coordinator update fails."""
    entry = await _init_full_control_with_options(hass, aioclient_mock, _IDLE_JSON)
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
    registry = er.async_get(hass)
    prewash_eid = registry.async_get_entity_id(
        "switch", DOMAIN, UNIQUE_ID_WASH_OPTION_PREWASH.format(entry.entry_id)
    )
    assert prewash_eid is not None
    assert hass.states.get(prewash_eid).state == "off"

    coordinator.last_update_success = False
    coordinator.async_update_listeners()
    await hass.async_block_till_done()

    assert hass.states.get(prewash_eid).state == "unavailable"


async def test_wash_option_resets_on_program_change(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    # Turn on prewash while Cotton is active, then change to Rapid.
    # The program-change event must reset _is_on to False.
    # (Rapid doesn't support prewash so available=False, confirming the reset fired.)
    entry = await _init_full_control_with_options(hass, aioclient_mock, _IDLE_JSON)
    registry = er.async_get(hass)

    prewash_eid = registry.async_get_entity_id(
        "switch", DOMAIN, UNIQUE_ID_WASH_OPTION_PREWASH.format(entry.entry_id)
    )
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": prewash_eid}, blocking=True
    )
    assert hass.states.get(prewash_eid).state == "on"

    program_eid = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_SELECT.format(entry.entry_id)
    )
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": program_eid, "option": "Rapid 30 Min."},
        blocking=True,
    )
    await hass.async_block_till_done()
    await hass.async_block_till_done()

    # Switch is unavailable on Rapid, which means _on_program_changed fired and reset it.
    assert hass.states.get(prewash_eid).state == "unavailable"


async def _init_full_control_nfc_dualtech(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    status_json: str,
    interface_type: str,
) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-full-control-nfc-dualtech",
        data={
            "device_model": "CBDO485TWME/1-S",
            "interface_type": "3D_DUAL",
            "is_washer_dryer": True,
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_PROGRAMS: _PROGRAMS,
            CONF_KEY_DOWNLOADABLE_PROGRAMS: [],
            CONF_KEY_INTERFACE_TYPE: interface_type,
        },
    )
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json?encrypted=0", text=status_json)
    _add_stats_mocks(aioclient_mock)
    entry.add_to_hass(hass)
    with (
        patch(
            "custom_components.vz_candy.select.load_downloadable_programs",
            return_value=_NFC_PROGRAMS,
        ),
        patch(
            "custom_components.vz_candy.button.load_downloadable_programs",
            return_value=_NFC_PROGRAMS,
        ),
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    registry = er.async_get(hass)
    nfc_switch_eid = registry.async_get_entity_id(
        "switch", DOMAIN, UNIQUE_ID_WASH_NFC_SWITCH.format(entry.entry_id)
    )
    assert nfc_switch_eid is not None
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": nfc_switch_eid}, blocking=True
    )
    return entry


async def test_start_button_sends_nfc_dualtech(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    entry = await _init_full_control_nfc_dualtech(
        hass, aioclient_mock, _IDLE_JSON, "3D_DUAL"
    )
    registry = er.async_get(hass)

    program_eid = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_SELECT.format(entry.entry_id)
    )
    assert program_eid is not None
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": program_eid, "option": "Home Care - Bathrobe"},
        blocking=True,
    )

    start_eid = registry.async_get_entity_id(
        "button", DOMAIN, UNIQUE_ID_WASH_START_BUTTON.format(entry.entry_id)
    )
    with patch(
        "custom_components.vz_candy.client.CandyClient.send_command",
        new_callable=AsyncMock,
    ) as mock_send:
        await hass.services.async_call(
            "button", "press", {"entity_id": start_eid}, blocking=True
        )

    mock_send.assert_called_once()
    qs: str = mock_send.call_args[0][0]
    assert "Write=1" in qs
    assert "Pa=0" in qs
    assert "Sel=0" in qs
    assert "PrNm=1" in qs
    assert "StSt=1" in qs
    assert "SpdTgt=10" in qs
    assert "SpdDef=8" in qs
    assert "OptMsk=16" in qs
    assert "RecipeId=D_56" in qs
    assert "CheckUpState=0" in qs
    assert "PrCode=" not in qs
    assert "PrStr=" not in qs


_COTTON_WD = {
    "program": {
        "position": 1,
        "name": "DUAL_WM_WD_PROGRAM_NAME_RESISTANT_COTTONS",
        "command_parameters": [
            {"command_parameter": {"name": "selector_position", "validation": "1"}},
            {"command_parameter": {"name": "pr_code", "validation": "65"}},
            {"command_parameter": {"name": "program_type", "validation": "W"}},
            {"command_parameter": {"name": "selector_position_dry", "validation": "1"}},
            {"command_parameter": {"name": "maximum_temperature", "validation": "90"}},
            {"command_parameter": {"name": "default_temperature", "validation": "60"}},
            {"command_parameter": {"name": "maximum_spin_speed", "validation": "1400"}},
            {"command_parameter": {"name": "default_spin_speed", "validation": "1000"}},
            {"command_parameter": {"name": "minimum_soil_level", "validation": "1"}},
            {"command_parameter": {"name": "maximum_soil_level", "validation": "3"}},
            {"command_parameter": {"name": "default_soil_level", "validation": "2"}},
            {"command_parameter": {"name": "steam", "validation": "0"}},
            {"command_parameter": {"name": "default_duration", "validation": "120"}},
            {"command_parameter": {"name": "dry", "validation": "255"}},
        ],
    }
}

_DELICATES_WD = {
    "program": {
        "position": 5,
        "name": "DUAL_WM_WD_PROGRAM_NAME_DELICATES",
        "command_parameters": [
            {"command_parameter": {"name": "selector_position", "validation": "5"}},
            {"command_parameter": {"name": "pr_code", "validation": "4"}},
            {"command_parameter": {"name": "program_type", "validation": "W"}},
            {"command_parameter": {"name": "maximum_temperature", "validation": "40"}},
            {"command_parameter": {"name": "default_temperature", "validation": "30"}},
            {"command_parameter": {"name": "maximum_spin_speed", "validation": "800"}},
            {"command_parameter": {"name": "default_spin_speed", "validation": "400"}},
            {"command_parameter": {"name": "minimum_soil_level", "validation": "1"}},
            {"command_parameter": {"name": "maximum_soil_level", "validation": "1"}},
            {"command_parameter": {"name": "default_soil_level", "validation": "1"}},
            {"command_parameter": {"name": "steam", "validation": "0"}},
            {"command_parameter": {"name": "default_duration", "validation": "59"}},
            {"command_parameter": {"name": "dry", "validation": "0"}},
        ],
    }
}

_HIGH_DRY_WD = {
    "program": {
        "position": 16,
        "name": "DUAL_WM_WD_PROGRAM_NAME_HIGH_DRY",
        "command_parameters": [
            {"command_parameter": {"name": "selector_position", "validation": "16"}},
            {"command_parameter": {"name": "pr_code", "validation": "45"}},
            {"command_parameter": {"name": "program_type", "validation": "D"}},
            {"command_parameter": {"name": "maximum_temperature", "validation": "0"}},
            {"command_parameter": {"name": "default_temperature", "validation": "0"}},
            {"command_parameter": {"name": "maximum_spin_speed", "validation": "0"}},
            {"command_parameter": {"name": "default_spin_speed", "validation": "0"}},
            {"command_parameter": {"name": "minimum_soil_level", "validation": "0"}},
            {"command_parameter": {"name": "maximum_soil_level", "validation": "0"}},
            {"command_parameter": {"name": "default_soil_level", "validation": "0"}},
            {"command_parameter": {"name": "steam", "validation": "0"}},
            {"command_parameter": {"name": "default_duration", "validation": "120"}},
            {"command_parameter": {"name": "dry", "validation": "255"}},
        ],
    }
}

_WD_PROGRAMS = [_COTTON_WD, _DELICATES_WD, _HIGH_DRY_WD]

_LOW_DRY_WD = {
    "program": {
        "position": 17,
        "name": "DUAL_WM_WD_PROGRAM_NAME_LOW_DRY",
        "command_parameters": [
            {"command_parameter": {"name": "selector_position", "validation": "16"}},
            {"command_parameter": {"name": "pr_code", "validation": "75"}},
            {"command_parameter": {"name": "program_type", "validation": "D"}},
            {"command_parameter": {"name": "maximum_temperature", "validation": "0"}},
            {"command_parameter": {"name": "default_temperature", "validation": "0"}},
            {"command_parameter": {"name": "maximum_spin_speed", "validation": "0"}},
            {"command_parameter": {"name": "default_spin_speed", "validation": "0"}},
            {"command_parameter": {"name": "minimum_soil_level", "validation": "0"}},
            {"command_parameter": {"name": "maximum_soil_level", "validation": "0"}},
            {"command_parameter": {"name": "default_soil_level", "validation": "0"}},
            {"command_parameter": {"name": "steam", "validation": "0"}},
            {"command_parameter": {"name": "default_duration", "validation": "120"}},
            {"command_parameter": {"name": "dry", "validation": "255"}},
        ],
    }
}

_WD_MULTI_DRY_PROGRAMS = [_COTTON_WD, _DELICATES_WD, _HIGH_DRY_WD, _LOW_DRY_WD]

_RAPID_WD = {
    "program": {
        "position": 16,
        "name": "DUAL_WM_WD_PROGRAM_NAME_RAPID_WASH_AND_DRY_59_MIN",
        "command_parameters": [
            {"command_parameter": {"name": "selector_position", "validation": "14"}},
            {"command_parameter": {"name": "pr_code", "validation": "16"}},
            {"command_parameter": {"name": "program_type", "validation": "W"}},
            {"command_parameter": {"name": "maximum_temperature", "validation": "30"}},
            {"command_parameter": {"name": "default_temperature", "validation": "30"}},
            {"command_parameter": {"name": "maximum_spin_speed", "validation": "1000"}},
            {"command_parameter": {"name": "default_spin_speed", "validation": "1000"}},
            {"command_parameter": {"name": "minimum_soil_level", "validation": "0"}},
            {"command_parameter": {"name": "maximum_soil_level", "validation": "0"}},
            {"command_parameter": {"name": "default_soil_level", "validation": "0"}},
            {"command_parameter": {"name": "steam", "validation": "0"}},
            {"command_parameter": {"name": "default_duration", "validation": "59"}},
            {"command_parameter": {"name": "dry", "validation": "0"}},
        ],
    }
}


async def _init_full_control_wd(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    status_json: str,
    programs: list[dict],
) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-full-control-wd",
        data={
            "device_model": "CBDO485TWME/1-S",
            "interface_type": "3D_DUAL",
            "is_washer_dryer": True,
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_IS_WASHER_DRYER: True,
            CONF_KEY_PROGRAMS: programs,
        },
    )
    aioclient_mock.get(f"http://{TEST_IP}/http-read.json?encrypted=0", text=status_json)
    _add_stats_mocks(aioclient_mock)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_program_type_select_created_for_washer_dryer(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Washer-dryers expose the Program Type selector with correct initial options."""
    entry = await _init_full_control_wd(hass, aioclient_mock, _IDLE_JSON, _WD_PROGRAMS)
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT)
    assert state is not None
    assert state.state == PROGRAM_TYPE_WASHING
    assert state.attributes["options"] == [
        PROGRAM_TYPE_WASHING,
        PROGRAM_TYPE_DRYING,
        PROGRAM_TYPE_WASH_AND_DRY,
    ]


async def test_program_select_filtering_across_program_types(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Program list dynamically filters based on the selected Program Type."""
    entry = await _init_full_control_wd(hass, aioclient_mock, _IDLE_JSON, _WD_PROGRAMS)
    registry = er.async_get(hass)
    type_id = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT.format(entry.entry_id)
    )
    prog_id = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_SELECT.format(entry.entry_id)
    )
    assert type_id is not None
    assert prog_id is not None

    # 1. In 'washing' mode: only wash programs appear
    prog_state = hass.states.get(prog_id)
    assert prog_state is not None
    assert "Whites" in prog_state.attributes["options"]
    assert "Delicates" in prog_state.attributes["options"]
    assert "High Heat Dry" not in prog_state.attributes["options"]

    # 2. Switch to 'drying' mode: only standalone dry programs appear
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": type_id, "option": PROGRAM_TYPE_DRYING},
        blocking=True,
    )
    prog_state = hass.states.get(prog_id)
    assert prog_state is not None
    assert prog_state.attributes["options"] == ["High Heat Dry"]
    assert prog_state.state == "High Heat Dry"

    # 3. Switch to 'wash_and_dry' mode: only combo-compatible wash programs appear
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": type_id, "option": PROGRAM_TYPE_WASH_AND_DRY},
        blocking=True,
    )
    prog_state = hass.states.get(prog_id)
    assert prog_state is not None
    assert prog_state.attributes["options"] == ["Whites"]
    assert prog_state.state == "Whites"


async def test_program_select_includes_rapid_wash_and_dry(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Rapid wash and dry appears in wash_and_dry mode even when catalog specifies program_type W."""
    programs = [_COTTON_WD, _DELICATES_WD, _HIGH_DRY_WD, _RAPID_WD]
    entry = await _init_full_control_wd(hass, aioclient_mock, _IDLE_JSON, programs)

    registry = er.async_get(hass)
    type_id = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT.format(entry.entry_id)
    )
    prog_id = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_SELECT.format(entry.entry_id)
    )
    assert type_id is not None
    assert prog_id is not None

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": type_id, "option": PROGRAM_TYPE_WASH_AND_DRY},
        blocking=True,
    )
    prog_state = hass.states.get(prog_id)
    assert prog_state is not None
    assert "Wash and Dry 59 Min." in prog_state.attributes["options"]
    assert "Whites" in prog_state.attributes["options"]


async def test_program_type_select_unavailable_when_running(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Program type selector is unavailable when the machine is running."""
    dry_running_json = """{
      "statusLavatrice": {
        "WiFiStatus": "1", "Err": "0", "MachMd": "2", "Pr": "16", "PrPh": "2",
        "PrCode": "45", "SLevel": "0", "Temp": "0", "SpinSp": "0",
        "DelVal": "0", "RemTime": "3600", "FillR": "0", "CheckUpState": "0"
      }
    }"""
    entry = await _init_full_control_wd(
        hass, aioclient_mock, dry_running_json, _WD_PROGRAMS
    )
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT)
    assert state is not None
    assert state.state == "unavailable"


async def test_dry_select_created_for_washer_dryer(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Washer-dryers expose the Dry Select entity defaulting to no_dry in washing mode."""
    entry = await _init_full_control_wd(hass, aioclient_mock, _IDLE_JSON, _WD_PROGRAMS)
    state = _state(hass, entry, "select", UNIQUE_ID_WASH_DRY_SELECT)
    assert state is not None
    assert state.state == DRY_TARGET_NO_DRY
    assert state.attributes["options"] == [DRY_TARGET_NO_DRY]


async def test_dry_select_options_and_switching_across_program_types(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Dry select options dynamically adapt to Program Type selections."""
    entry = await _init_full_control_wd(hass, aioclient_mock, _IDLE_JSON, _WD_PROGRAMS)
    registry = er.async_get(hass)
    type_id = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT.format(entry.entry_id)
    )
    dry_id = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_DRY_SELECT.format(entry.entry_id)
    )
    assert type_id is not None
    assert dry_id is not None

    # 1. Initially in 'washing': only 'no_dry' is available
    dry_state = hass.states.get(dry_id)
    assert dry_state is not None
    assert dry_state.state == DRY_TARGET_NO_DRY
    assert dry_state.attributes["options"] == [DRY_TARGET_NO_DRY]

    # 2. Switch to 'wash_and_dry': exposes all dry targets and defaults to cupboard_dry
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": type_id, "option": PROGRAM_TYPE_WASH_AND_DRY},
        blocking=True,
    )
    dry_state = hass.states.get(dry_id)
    assert dry_state is not None
    assert dry_state.state == DRY_TARGET_CUPBOARD_DRY
    assert dry_state.attributes["options"] == DRY_TARGET_OPTIONS_ONLY_DRY

    # 3. User selects iron_dry
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": dry_id, "option": DRY_TARGET_IRON_DRY},
        blocking=True,
    )
    dry_state = hass.states.get(dry_id)
    assert dry_state is not None
    assert dry_state.state == DRY_TARGET_IRON_DRY

    # 4. Switch to 'drying' (standalone dry): exposes dry targets only
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": type_id, "option": PROGRAM_TYPE_DRYING},
        blocking=True,
    )
    dry_state = hass.states.get(dry_id)
    assert dry_state is not None
    assert dry_state.attributes["options"] == DRY_TARGET_OPTIONS_ONLY_DRY
    assert dry_state.state == DRY_TARGET_IRON_DRY

    # 5. User selects extra_dry
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": dry_id, "option": DRY_TARGET_EXTRA_DRY},
        blocking=True,
    )
    dry_state = hass.states.get(dry_id)
    assert dry_state is not None
    assert dry_state.state == DRY_TARGET_EXTRA_DRY

    # 6. Switch back to 'washing': clamped back to 'no_dry'
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": type_id, "option": PROGRAM_TYPE_WASHING},
        blocking=True,
    )
    dry_state = hass.states.get(dry_id)
    assert dry_state is not None
    assert dry_state.state == DRY_TARGET_NO_DRY
    assert dry_state.attributes["options"] == [DRY_TARGET_NO_DRY]


@pytest.mark.parametrize(
    ("model", "interface", "program_type", "target", "delay", "dry_param"),
    [
        pytest.param(
            "CBDO485TWME/1-S",
            "3D_DUAL",
            PROGRAM_TYPE_WASH_AND_DRY,
            DRY_TARGET_EXTRA_DRY,
            120,
            ("Dry", "1"),
            id="delayed-extra",
        ),
        pytest.param(
            "CBDO485TWME/1-S",
            "3D_DUAL",
            PROGRAM_TYPE_WASH_AND_DRY,
            DRY_TARGET_EXTRA_DRY,
            0,
            ("Dry", "1"),
            id="immediate-extra",
        ),
        pytest.param(
            "CBDO485TWME/1-S",
            "3D_DUAL",
            PROGRAM_TYPE_WASH_AND_DRY,
            DRY_TARGET_CUPBOARD_DRY,
            120,
            ("Dry", "2"),
            id="delayed-cupboard",
        ),
        pytest.param(
            "CBDO485TWME/1-S",
            "3D_DUAL",
            PROGRAM_TYPE_WASH_AND_DRY,
            DRY_TARGET_IRON_DRY,
            120,
            ("Dry", "3"),
            id="delayed-iron",
        ),
        pytest.param(
            "CBDO485TWME/1-S",
            "3D_DUAL",
            PROGRAM_TYPE_WASH_AND_DRY,
            DRY_TARGET_CUPBOARD_DRY,
            0,
            ("Dry", "2"),
            id="immediate-cupboard",
        ),
        pytest.param(
            "CBDO485TWME/1-S",
            "3D_DUAL",
            PROGRAM_TYPE_WASH_AND_DRY,
            DRY_TARGET_IRON_DRY,
            0,
            ("Dry", "3"),
            id="immediate-iron",
        ),
        pytest.param(
            "CBDO485TWME/1-S",
            "3D_DUAL",
            PROGRAM_TYPE_WASHING,
            DRY_TARGET_NO_DRY,
            120,
            ("Option", "0"),
            id="wash-only",
        ),
        pytest.param(
            "CBDO485TWME/1-S",
            "3D_DUAL",
            PROGRAM_TYPE_DRYING,
            DRY_TARGET_CUPBOARD_DRY,
            0,
            ("Option", "2"),
            id="standalone-drying",
        ),
        pytest.param(
            "CBDO485TWME/1-S",
            "3D_DUAL",
            PROGRAM_TYPE_WASH_AND_DRY,
            DRY_TARGET_60_MIN,
            120,
            ("Dry", "7"),
            id="delayed-timed-60",
        ),
        pytest.param(
            "CBDO485TWME/1-S",
            "3D_DUAL",
            PROGRAM_TYPE_WASH_AND_DRY,
            DRY_TARGET_60_MIN,
            0,
            ("Dry", "7"),
            id="immediate-timed-60",
        ),
        pytest.param(
            "CBDO485TWME/1-S",
            "3D_DUAL",
            PROGRAM_TYPE_WASH_AND_DRY,
            DRY_TARGET_90_MIN,
            120,
            ("Dry", "6"),
            id="delayed-timed-90",
        ),
        pytest.param(
            "CBDO485TWME/1-S",
            "3D_DUAL",
            PROGRAM_TYPE_WASH_AND_DRY,
            DRY_TARGET_90_MIN,
            0,
            ("Dry", "6"),
            id="immediate-timed-90",
        ),
        pytest.param(
            "CBDO485TWME/1-S",
            "3D_DUAL",
            PROGRAM_TYPE_WASH_AND_DRY,
            DRY_TARGET_120_MIN,
            120,
            ("Dry", "5"),
            id="delayed-timed-120",
        ),
        pytest.param(
            "CBDO485TWME/1-S",
            "3D_DUAL",
            PROGRAM_TYPE_WASH_AND_DRY,
            DRY_TARGET_120_MIN,
            0,
            ("Dry", "5"),
            id="immediate-timed-120",
        ),
        pytest.param(
            "CBDO485TWME/1-S",
            "3D_DUAL",
            PROGRAM_TYPE_WASH_AND_DRY,
            DRY_TARGET_30_MIN,
            120,
            ("Dry", "8"),
            id="delayed-timed-30",
        ),
        pytest.param(
            "CBDO485TWME/1-S",
            "3D_DUAL",
            PROGRAM_TYPE_WASH_AND_DRY,
            DRY_TARGET_30_MIN,
            0,
            ("Dry", "8"),
            id="immediate-timed-30",
        ),
    ],
)
async def test_cbdo485twme_start_drying_parameter(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    model: str,
    interface: str,
    program_type: str,
    target: str,
    delay: int,
    dry_param: tuple[str, str],
) -> None:
    """Compare the full start request with the command verified on Special 49."""
    special_49 = {
        "program": {
            "position": 1,
            "name": "DUAL_WM_WD_PROGRAM_NAME_SPECIAL_49",
            "command_parameters": {
                "selector_position": "1",
                "selector_position_dry": "7",
                "program_type": "W",
                "default_temperature": "40",
                "maximum_temperature": "40",
                "default_spin_speed": "800",
                "maximum_spin_speed": "1400",
                "dry": "255",
            },
        },
    }
    raw_status = json.loads(_IDLE_JSON)
    del raw_status["statusLavatrice"]["PrCode"]
    entry = await _init_full_control_custom(
        hass,
        aioclient_mock,
        json.dumps(raw_status),
        {
            CONF_KEY_DEVICE_MODEL: model,
            CONF_KEY_INTERFACE_TYPE: interface,
            CONF_KEY_IS_WASHER_DRYER: True,
            CONF_KEY_PROGRAMS: [special_49, _HIGH_DRY_WD],
        },
    )
    registry = er.async_get(hass)
    for unique_id, option in (
        (UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, program_type),
        (UNIQUE_ID_WASH_DRY_SELECT, target),
    ):
        entity_id = registry.async_get_entity_id(
            "select", DOMAIN, unique_id.format(entry.entry_id)
        )
        assert entity_id is not None
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": entity_id, "option": option},
            blocking=True,
        )
    delay_id = registry.async_get_entity_id(
        "number", DOMAIN, UNIQUE_ID_WASH_DELAY_NUMBER.format(entry.entry_id)
    )
    assert delay_id is not None
    await hass.services.async_call(
        "number", "set_value", {"entity_id": delay_id, "value": delay}, blocking=True
    )
    start_id = registry.async_get_entity_id(
        "button", DOMAIN, UNIQUE_ID_WASH_START_BUTTON.format(entry.entry_id)
    )
    assert start_id is not None
    aioclient_mock.get(f"http://{TEST_IP}/http-write.json", status=200, text="")
    await hass.services.async_call(
        "button", "press", {"entity_id": start_id}, blocking=True
    )

    (write,) = [
        call[1]
        for call in aioclient_mock.mock_calls
        if call[1].path == "/http-write.json"
    ]
    assert dict(write.query) == {
        "encrypted": "0",
        "Write": "1",
        "Pa": "0",
        "Sel": "0",
        "PrNm": "16" if program_type == PROGRAM_TYPE_DRYING else "1",
        **({"DelMd": "1", "DelVl": "2"} if delay else {"StSt": "1"}),
        "Stm": "0",
        dry_param[0]: dry_param[1],
        "RecipeId": "0",
        "CheckUpState": "0",
    }


async def test_start_button_unknown_dry_target_raises(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Unknown dry target state in the entity state machine raises ValueError upon start."""
    entry = await _init_full_control_wd(hass, aioclient_mock, _IDLE_JSON, _WD_PROGRAMS)
    registry = er.async_get(hass)
    dry_id = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_DRY_SELECT.format(entry.entry_id)
    )
    start_id = registry.async_get_entity_id(
        "button", DOMAIN, UNIQUE_ID_WASH_START_BUTTON.format(entry.entry_id)
    )
    assert dry_id is not None
    assert start_id is not None

    hass.states.async_set(dry_id, "invalid_target")

    with pytest.raises(ValueError, match="Unknown dry target: invalid_target"):
        await hass.services.async_call(
            "button", "press", {"entity_id": start_id}, blocking=True
        )


async def test_program_disambiguation_same_selector_position(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Selector position shared across multiple drying programs correctly disambiguates via PrCode."""
    low_dry_idle_json = """{
      "statusLavatrice": {
        "WiFiStatus": "1", "Err": "0", "MachMd": "1", "Pr": "16", "PrPh": "0",
        "PrCode": "75", "SLevel": "0", "Temp": "0", "SpinSp": "0",
        "DelVal": "0", "RemTime": "0", "FillR": "0", "CheckUpState": "0"
      }
    }"""
    entry = await _init_full_control_wd(
        hass, aioclient_mock, low_dry_idle_json, _WD_MULTI_DRY_PROGRAMS
    )
    prog_state = _state(hass, entry, "select", UNIQUE_ID_WASH_PROGRAM_SELECT)
    type_state = _state(hass, entry, "select", UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT)
    assert prog_state is not None
    assert prog_state.state == "Low Heat Dry"
    assert type_state is not None
    assert type_state.state == PROGRAM_TYPE_DRYING


async def test_estimated_duration_washer_dryer_combinations(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Estimated duration sensor dynamically updates when changing program type and dry target."""
    entry = await _init_full_control_wd(hass, aioclient_mock, _IDLE_JSON, _WD_PROGRAMS)
    registry = er.async_get(hass)
    type_id = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT.format(entry.entry_id)
    )
    dry_id = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_DRY_SELECT.format(entry.entry_id)
    )
    dur_id = registry.async_get_entity_id(
        "sensor", DOMAIN, UNIQUE_ID_WASH_ESTIMATED_DURATION.format(entry.entry_id)
    )
    assert type_id is not None
    assert dry_id is not None
    assert dur_id is not None

    # Default washing mode (Cotton): default duration = 120 min, dry_target = no_dry (+0)
    dur_state = hass.states.get(dur_id)
    assert dur_state is not None
    assert dur_state.state == "120"

    # Switch to wash_and_dry mode: dry_target defaults to cupboard_dry (+120 min)
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": type_id, "option": PROGRAM_TYPE_WASH_AND_DRY},
        blocking=True,
    )
    dur_state = hass.states.get(dur_id)
    assert dur_state is not None
    assert dur_state.state == "240"  # 120 wash + 120 dry

    # Change dry target to iron_dry (+90 min)
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": dry_id, "option": DRY_TARGET_IRON_DRY},
        blocking=True,
    )
    dur_state = hass.states.get(dur_id)
    assert dur_state is not None
    assert dur_state.state == "210"  # 120 wash + 90 dry

    # Switch to standalone drying mode (High Heat Dry): returns dry duration
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": type_id, "option": PROGRAM_TYPE_DRYING},
        blocking=True,
    )
    dur_state = hass.states.get(dur_id)
    assert dur_state is not None
    assert dur_state.state == "90"  # iron_dry duration

    # Change dry target to extra_dry (+150 min)
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": dry_id, "option": DRY_TARGET_EXTRA_DRY},
        blocking=True,
    )
    dur_state = hass.states.get(dur_id)
    assert dur_state is not None
    assert dur_state.state == "150"


async def test_program_description_disambiguation_multi_programs_same_selector(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Description sensor correctly disambiguates between drying cycles sharing selector 16."""
    low_dry_idle_json = """{
      "statusLavatrice": {
        "WiFiStatus": "1", "Err": "0", "MachMd": "1", "Pr": "16", "PrPh": "0",
        "PrCode": "75", "SLevel": "0", "Temp": "0", "SpinSp": "0",
        "DelVal": "0", "RemTime": "0", "FillR": "0", "CheckUpState": "0"
      }
    }"""
    entry = await _init_full_control_wd(
        hass, aioclient_mock, low_dry_idle_json, _WD_MULTI_DRY_PROGRAMS
    )
    desc_state = _state(hass, entry, "select", UNIQUE_ID_WASH_PROGRAM_DESCRIPTION)
    assert desc_state is not None
    assert desc_state.state.startswith("Low temperature drying programme")


async def test_scheduled_finish_idle_updates_on_dry_target_change(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Scheduled finish sensor shifts finish time when program type and dry target change."""
    entry = await _init_full_control_wd(hass, aioclient_mock, _IDLE_JSON, _WD_PROGRAMS)
    registry = er.async_get(hass)
    type_id = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT.format(entry.entry_id)
    )
    dry_id = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_DRY_SELECT.format(entry.entry_id)
    )
    delay_id = registry.async_get_entity_id(
        "number", DOMAIN, UNIQUE_ID_WASH_DELAY_NUMBER.format(entry.entry_id)
    )
    assert type_id is not None
    assert dry_id is not None
    assert delay_id is not None

    await hass.services.async_call(
        "number", "set_value", {"entity_id": delay_id, "value": 60}, blocking=True
    )

    fixed_now = dt.datetime(2025, 1, 1, 12, 0, 0, tzinfo=dt.UTC)
    with patch("homeassistant.util.dt.now", return_value=fixed_now):
        # 1. Washing mode: Cotton (120m) + Delay (60m) = 180m -> 15:00
        hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR].async_set_updated_data(
            hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR].data
        )
        await hass.async_block_till_done()
        finish_state = _state(hass, entry, "sensor", UNIQUE_ID_WASH_SCHEDULED_FINISH)
        assert finish_state is not None
        assert "2025-01-01T15:00:00" in finish_state.state

        # 2. Switch to wash_and_dry mode: adds cupboard_dry (+120m) = 300m -> 17:00
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": type_id, "option": PROGRAM_TYPE_WASH_AND_DRY},
            blocking=True,
        )
        finish_state = _state(hass, entry, "sensor", UNIQUE_ID_WASH_SCHEDULED_FINISH)
        assert finish_state is not None
        assert "2025-01-01T17:00:00" in finish_state.state

        # 3. Change dry target to iron_dry (+90m): 120m + 60m + 90m = 270m -> 16:30
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": dry_id, "option": DRY_TARGET_IRON_DRY},
            blocking=True,
        )
        finish_state = _state(hass, entry, "sensor", UNIQUE_ID_WASH_SCHEDULED_FINISH)
        assert finish_state is not None
        assert "2025-01-01T16:30:00" in finish_state.state


async def test_start_button_dry_program_with_zero_dry_target_raises(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Attempting to start a drying cycle when dry_target is 0 raises ValueError."""
    entry = await _init_full_control_wd(hass, aioclient_mock, _IDLE_JSON, _WD_PROGRAMS)
    registry = er.async_get(hass)
    type_id = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT.format(entry.entry_id)
    )
    start_id = registry.async_get_entity_id(
        "button", DOMAIN, UNIQUE_ID_WASH_START_BUTTON.format(entry.entry_id)
    )
    assert type_id is not None
    assert start_id is not None

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": type_id, "option": PROGRAM_TYPE_DRYING},
        blocking=True,
    )

    with (
        patch(
            "custom_components.vz_candy.button.WashStartButton._get_dry_target",
            return_value=0,
        ),
        pytest.raises(
            ValueError,
            match="Cannot start drying cycle without a valid dry target setting",
        ),
    ):
        await hass.services.async_call(
            "button", "press", {"entity_id": start_id}, blocking=True
        )


async def test_start_button_wash_and_dry_without_dry_target_raises(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """WashStartButton raises ValueError if wash_and_dry mode is selected with dry target 0."""
    entry = await _init_full_control_wd(hass, aioclient_mock, _IDLE_JSON, _WD_PROGRAMS)
    registry = er.async_get(hass)
    type_id = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT.format(entry.entry_id)
    )
    start_id = registry.async_get_entity_id(
        "button", DOMAIN, UNIQUE_ID_WASH_START_BUTTON.format(entry.entry_id)
    )
    assert type_id is not None
    assert start_id is not None

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": type_id, "option": PROGRAM_TYPE_WASH_AND_DRY},
        blocking=True,
    )

    with (
        patch(
            "custom_components.vz_candy.button.WashStartButton._get_dry_target",
            return_value=0,
        ),
        pytest.raises(
            ValueError,
            match="Cannot start wash and dry cycle without a valid dry target setting",
        ),
    ):
        await hass.services.async_call(
            "button", "press", {"entity_id": start_id}, blocking=True
        )


async def test_sub_selects_and_switch_disambiguate_programs_by_program_code(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Sub-selects and switches match program_code on multiplexed dial selector positions."""
    cotton_with_steam = copy.deepcopy(_COTTON_WD)
    for cp in cotton_with_steam["program"]["command_parameters"]:
        if cp["command_parameter"]["name"] == "steam":
            cp["command_parameter"]["validation"] = "1"

    entry = await _init_full_control_wd(
        hass,
        aioclient_mock,
        _IDLE_JSON,
        [cotton_with_steam, _HIGH_DRY_WD, _LOW_DRY_WD],
    )
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]

    # Telemetry reports dial position 16 with PrCode 75 (LOW_DRY, max_temp=0, max_spin=0, steam=False)
    payload = json.loads(_IDLE_JSON)["statusLavatrice"]
    payload["Pr"] = "16"
    payload["PrCode"] = "75"
    status_low = WashingMachineStatus.from_json(payload)
    coordinator.async_set_updated_data(status_low)
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    temp_id = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_TEMP_SELECT.format(entry.entry_id)
    )
    spin_id = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_SPIN_SELECT.format(entry.entry_id)
    )
    soil_id = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_SOIL_SELECT.format(entry.entry_id)
    )
    steam_id = registry.async_get_entity_id(
        "switch", DOMAIN, UNIQUE_ID_WASH_STEAM_SWITCH.format(entry.entry_id)
    )

    assert temp_id is not None
    assert spin_id is not None
    assert soil_id is not None
    assert steam_id is not None

    temp_entity = hass.data["select"].get_entity(temp_id)
    spin_entity = hass.data["select"].get_entity(spin_id)
    soil_entity = hass.data["select"].get_entity(soil_id)
    steam_entity = hass.data["switch"].get_entity(steam_id)

    assert temp_entity._active_program().pr_code == 75
    assert spin_entity._active_program().pr_code == 75
    assert soil_entity._active_program().pr_code == 75
    assert steam_entity._active_program().pr_code == 75

    # When running, wash program select is unavailable and steam switch falls back to telemetry
    payload["MachMd"] = "2"
    status_running = WashingMachineStatus.from_json(payload)
    coordinator.async_set_updated_data(status_running)
    await hass.async_block_till_done()

    assert steam_entity._active_program().pr_code == 75


async def test_start_button_unknown_program_error(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Test start button raises ValueError when program select has unknown name."""
    entry = await _init_full_control(hass, aioclient_mock, _IDLE_JSON)
    registry = er.async_get(hass)

    start_eid = registry.async_get_entity_id(
        "button", DOMAIN, UNIQUE_ID_WASH_START_BUTTON.format(entry.entry_id)
    )
    prog_eid = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_SELECT.format(entry.entry_id)
    )
    assert start_eid is not None
    assert prog_eid is not None

    hass.states.async_set(prog_eid, "Nonexistent Program")

    with pytest.raises(
        ValueError,
        match="Cannot start: program 'Nonexistent Program' not found in catalog",
    ):
        await hass.services.async_call(
            "button", "press", {"entity_id": start_eid}, blocking=True
        )
