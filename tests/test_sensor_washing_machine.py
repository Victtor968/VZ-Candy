import asyncio
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

from homeassistant.components.sensor import SensorExtraStoredData
from homeassistant.const import CONF_IP_ADDRESS, CONF_PASSWORD, EVENT_STATE_CHANGED
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import entity_registry, entity_registry as er
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    mock_restore_cache_with_extra_data,
)
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.vz_candy import (
    CONF_KEY_USE_ENCRYPTION,
    SCAN_INTERVAL_RESTING,
    number as candy_number,
    select as candy_select,
)
from custom_components.vz_candy.client.model import DownloadableProgram
from custom_components.vz_candy.const import (
    CONF_KEY_DOWNLOADABLE_PROGRAMS,
    CONF_KEY_MODE,
    CONF_KEY_PROGRAMS,
    DATA_KEY_COORDINATOR,
    DATA_KEY_STATS_COORDINATOR,
    DOMAIN,
    MODE_FULL_CONTROL,
    UNIQUE_ID_WASH_CYCLE_CAPACITY,
    UNIQUE_ID_WASH_DELAY_NUMBER,
    UNIQUE_ID_WASH_LIQUID_DETERGENT,
    UNIQUE_ID_WASH_POWDER_DETERGENT,
    UNIQUE_ID_WASH_PROGRAM_SELECT,
    UNIQUE_ID_WASH_SCHEDULED_START,
)

from .common import TEST_IP, init_integration

_TEST_PROGRAMS = [
    {
        "program": {
            "position": 1,
            "name": "DUAL_WM_WD_PROGRAM_NAME_SPECIAL_39",
            "command_parameters": [
                {"command_parameter": {"name": "selector_position", "validation": "1"}},
                {"command_parameter": {"name": "pr_code", "validation": "136"}},
            ],
        }
    },
    {
        "program": {
            "position": 8,
            "name": "DUAL_WM_WD_PROGRAM_NAME_RAPID_30_MIN",
            "command_parameters": [
                {"command_parameter": {"name": "selector_position", "validation": "7"}},
                {"command_parameter": {"name": "pr_code", "validation": "71"}},
            ],
        }
    },
]


def load_fixture(name: str) -> str:
    """Load synthetic telemetry independently of HA's fixture layout."""
    return (Path(__file__).parent / "fixtures" / name).read_text(encoding="utf-8")


_TEST_NFC_NEW_CLOTHES = DownloadableProgram(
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


async def test_program_sensor_standard_program(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Test wash program sensor displaying standard program name when RecipeId is 0."""
    status_payload = (
        load_fixture("washing_machine/idle.json")
        .replace('"Pr": "1"', '"Pr": "7"')
        .replace('"PrCode": "136"', '"PrCode": "71"')
        .replace('"RecipeId": "0"', '"RecipeId": "0"')
    )
    with patch(
        "custom_components.vz_candy.sensor.load_downloadable_programs",
        return_value=[_TEST_NFC_NEW_CLOTHES],
    ):
        await init_integration(
            hass,
            aioclient_mock,
            status_payload,
            statistics_response='{"statusCounters": {"Temp0to30": "318", "Temp40": "70", "Temp60to90": "0"}}',
            extra_config_data={
                CONF_KEY_PROGRAMS: _TEST_PROGRAMS,
                CONF_KEY_DOWNLOADABLE_PROGRAMS: [],
            },
        )

    state = hass.states.get("sensor.vz_candy_cbdo485twme_1_s_wash_program")
    assert state
    assert state.state == "Rapid 30 Min."
    assert state.attributes.get("recipe_id") is None


async def test_program_sensor_special_program(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Test wash program sensor displaying downloadable program name when RecipeId is D_33."""
    status_payload = (
        load_fixture("washing_machine/idle.json")
        .replace('"Pr": "1"', '"Pr": "7"')
        .replace('"PrCode": "136"', '"PrCode": "71"')
        .replace('"RecipeId": "0"', '"RecipeId": "D_33"')
    )
    with patch(
        "custom_components.vz_candy.sensor.load_downloadable_programs",
        return_value=[_TEST_NFC_NEW_CLOTHES],
    ):
        await init_integration(
            hass,
            aioclient_mock,
            status_payload,
            statistics_response='{"statusCounters": {"Temp0to30": "318", "Temp40": "70", "Temp60to90": "0"}}',
            extra_config_data={
                CONF_KEY_PROGRAMS: _TEST_PROGRAMS,
                CONF_KEY_DOWNLOADABLE_PROGRAMS: [],
            },
        )

    state = hass.states.get("sensor.vz_candy_cbdo485twme_1_s_wash_program")
    assert state
    assert state.state == "New Clothes"
    assert state.attributes["recipe_id"] == "D_33"


async def test_program_sensor_special_program_numeric_recipe_id(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Test wash program sensor matching downloadable program with numeric string RecipeId."""
    status_payload = (
        load_fixture("washing_machine/idle.json")
        .replace('"Pr": "1"', '"Pr": "7"')
        .replace('"PrCode": "136"', '"PrCode": "71"')
        .replace('"RecipeId": "0"', '"RecipeId": "33"')
    )
    with patch(
        "custom_components.vz_candy.sensor.load_downloadable_programs",
        return_value=[_TEST_NFC_NEW_CLOTHES],
    ):
        await init_integration(
            hass,
            aioclient_mock,
            status_payload,
            statistics_response='{"statusCounters": {"Temp0to30": "318", "Temp40": "70", "Temp60to90": "0"}}',
            extra_config_data={
                CONF_KEY_PROGRAMS: _TEST_PROGRAMS,
                CONF_KEY_DOWNLOADABLE_PROGRAMS: [],
            },
        )

    state = hass.states.get("sensor.vz_candy_cbdo485twme_1_s_wash_program")
    assert state
    assert state.state == "New Clothes"
    assert state.attributes["recipe_id"] == "33"


async def test_program_sensor_special_program_unknown_recipe_id_fallback(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Test fallback to standard base program when RecipeId is not in downloadable catalog."""
    status_payload = (
        load_fixture("washing_machine/idle.json")
        .replace('"Pr": "1"', '"Pr": "7"')
        .replace('"PrCode": "136"', '"PrCode": "71"')
        .replace('"RecipeId": "0"', '"RecipeId": "D_999"')
    )
    with patch(
        "custom_components.vz_candy.sensor.load_downloadable_programs",
        return_value=[_TEST_NFC_NEW_CLOTHES],
    ):
        await init_integration(
            hass,
            aioclient_mock,
            status_payload,
            statistics_response='{"statusCounters": {"Temp0to30": "318", "Temp40": "70", "Temp60to90": "0"}}',
            extra_config_data={
                CONF_KEY_PROGRAMS: _TEST_PROGRAMS,
                CONF_KEY_DOWNLOADABLE_PROGRAMS: [],
            },
        )

    state = hass.states.get("sensor.vz_candy_cbdo485twme_1_s_wash_program")
    assert state
    assert state.state == "Rapid 30 Min."
    assert state.attributes["recipe_id"] == "D_999"


async def test_program_sensor_legacy_downloadable_position_match(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Test displaying downloadable program name when matched by dial position with RecipeId 0."""
    status_payload = (
        load_fixture("washing_machine/idle.json")
        .replace('"Pr": "1"', '"Pr": "33"')
        .replace('"RecipeId": "0"', '"RecipeId": "0"')
    )
    with patch(
        "custom_components.vz_candy.sensor.load_downloadable_programs",
        return_value=[_TEST_NFC_NEW_CLOTHES],
    ):
        await init_integration(
            hass,
            aioclient_mock,
            status_payload,
            statistics_response='{"statusCounters": {"Temp0to30": "318", "Temp40": "70", "Temp60to90": "0"}}',
            extra_config_data={
                CONF_KEY_PROGRAMS: _TEST_PROGRAMS,
                CONF_KEY_DOWNLOADABLE_PROGRAMS: [],
            },
        )

    state = hass.states.get("sensor.vz_candy_cbdo485twme_1_s_wash_program")
    assert state
    assert state.state == "New Clothes"


async def test_remaining_time_sensor_idle(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    await init_integration(
        hass, aioclient_mock, load_fixture("washing_machine/idle.json")
    )

    state = hass.states.get("sensor.vz_candy_cbdo485twme_1_s_wash_cycle_remaining_time")

    assert state
    assert state.state == "0"
    assert state.attributes == {
        "device_class": "duration",
        "friendly_name": "VZ Candy CBDO485TWME/1-S Wash cycle remaining time",
        "icon": "mdi:progress-clock",
        "unit_of_measurement": "min",
    }


async def test_total_cycles_shows_cached_value_after_offline_startup(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Total cycles sensor should show last known value when stats fetch fails at startup."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="123-456",
        data={
            "device_model": "CBDO485TWME/1-S",
            "interface_type": "3D_DUAL",
            "is_washer_dryer": True,
            CONF_IP_ADDRESS: TEST_IP,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
        },
    )
    entry.add_to_hass(hass)

    # Pre-register the total cycles entity so the integration knows it existed before.
    # Capture the returned entry to get the actual entity_id assigned by HA.
    registry = entity_registry.async_get(hass)
    cycles_entry = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{entry.entry_id}-wash_total_cycles",
        config_entry=entry,
    )

    # Seed the RestoreSensor cache using the actual entity_id HA assigned
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State(cycles_entry.entity_id, "40"),
                SensorExtraStoredData(
                    native_value=40, native_unit_of_measurement=None
                ).as_dict(),
            )
        ],
    )

    # Device status is reachable, but statistics endpoint is not registered (offline)
    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=0",
        text=load_fixture("washing_machine/idle.json"),
    )

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(cycles_entry.entity_id)
    assert state is not None
    assert state.state == "40"


async def test_soil_level_sensor_idle(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    await init_integration(
        hass, aioclient_mock, load_fixture("washing_machine/idle.json")
    )

    state = hass.states.get("sensor.vz_candy_cbdo485twme_1_s_wash_stain_level")

    assert state
    assert state.state == "unknown"  # SLevel=0 has no label
    assert state.attributes == {
        "friendly_name": "VZ Candy CBDO485TWME/1-S Wash stain level",
        "icon": "mdi:water-opacity",
        "options": ["low", "normal", "high"],
        "device_class": "enum",
    }


async def test_soil_level_sensor_running(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    await init_integration(
        hass, aioclient_mock, load_fixture("washing_machine/running_wash.json")
    )

    state = hass.states.get("sensor.vz_candy_cbdo485twme_1_s_wash_stain_level")

    assert state
    assert state.state == "normal"  # SLevel=2


async def test_statistics_not_fetched_when_machine_is_off(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Stats coordinator must not call the device when machine_state is OFF."""
    await init_integration(
        hass,
        aioclient_mock,
        load_fixture("washing_machine/idle.json"),
        statistics_response=load_fixture("washing_machine/statistics.json"),
    )

    config_entries = hass.config_entries.async_entries(DOMAIN)
    entry_id = config_entries[0].entry_id
    coordinator = hass.data[DOMAIN][entry_id][DATA_KEY_COORDINATOR]
    stats_coordinator = hass.data[DOMAIN][entry_id][DATA_KEY_STATS_COORDINATOR]

    # Simulate device going offline — coordinator now holds MachineState.OFF
    with patch(
        "custom_components.vz_candy.client.CandyClient.status",
        side_effect=TimeoutError,
    ):
        for _ in range(3):
            await coordinator.async_refresh()
            await hass.async_block_till_done()

    # Now trigger a stats poll; network must NOT be called
    with patch(
        "custom_components.vz_candy.client.CandyClient.fetch_statistics",
        side_effect=AssertionError(
            "fetch_statistics must not be called when machine is off"
        ),
    ):
        await stats_coordinator.async_refresh()
        await hass.async_block_till_done()

    state = hass.states.get("sensor.vz_candy_cbdo485twme_1_s_total_wash_cycles")
    assert state is not None
    assert state.state.isdigit()


_PROGRAM_NO_DOSE = [
    {
        "program": {
            "position": 7,
            "name": "DUAL_WM_WD_PROGRAM_NAME_RAPID_14_MIN",
            "command_parameters": [
                {
                    "command_parameter": {
                        "name": "selector_position",
                        "validation": "7",
                    }
                },
                {
                    "command_parameter": {
                        "name": "pr_code",
                        "validation": "39",
                    }
                },
                {
                    "command_parameter": {
                        "name": "maximum_temperature",
                        "validation": "30",
                    }
                },
                {
                    "command_parameter": {
                        "name": "default_temperature",
                        "validation": "30",
                    }
                },
                {
                    "command_parameter": {
                        "name": "maximum_spin_speed",
                        "validation": "1200",
                    }
                },
                {
                    "command_parameter": {
                        "name": "default_spin_speed",
                        "validation": "800",
                    }
                },
                {
                    "command_parameter": {
                        "name": "minimum_soil_level",
                        "validation": "1",
                    }
                },
                {
                    "command_parameter": {
                        "name": "maximum_soil_level",
                        "validation": "1",
                    }
                },
                {
                    "command_parameter": {
                        "name": "default_soil_level",
                        "validation": "1",
                    }
                },
            ],
        }
    }
]

_PROGRAM_WITH_DOSE = [
    {
        "program": {
            "position": 16,
            "name": "DUAL_WM_WD_PROGRAM_NAME_RESISTANT_COTTONS",
            "command_parameters": [
                {
                    "command_parameter": {
                        "name": "selector_position",
                        "validation": "14",
                    }
                },
                {
                    "command_parameter": {
                        "name": "pr_code",
                        "validation": "65",
                    }
                },
                {
                    "command_parameter": {
                        "name": "maximum_temperature",
                        "validation": "90",
                    }
                },
                {
                    "command_parameter": {
                        "name": "default_temperature",
                        "validation": "60",
                    }
                },
                {
                    "command_parameter": {
                        "name": "maximum_spin_speed",
                        "validation": "1200",
                    }
                },
                {
                    "command_parameter": {
                        "name": "default_spin_speed",
                        "validation": "1200",
                    }
                },
                {
                    "command_parameter": {
                        "name": "minimum_soil_level",
                        "validation": "1",
                    }
                },
                {
                    "command_parameter": {
                        "name": "maximum_soil_level",
                        "validation": "3",
                    }
                },
                {
                    "command_parameter": {
                        "name": "default_soil_level",
                        "validation": "3",
                    }
                },
                {
                    "command_parameter": {
                        "name": "liquid_detergent_dose",
                        "validation": "4",
                    }
                },
                {
                    "command_parameter": {
                        "name": "powder_detergent_dose",
                        "validation": "4",
                    }
                },
                {
                    "command_parameter": {
                        "name": "max_cycle_capacity",
                        "validation": "8",
                    }
                },
            ],
        }
    }
]


def _detergent_entity_id(
    hass: HomeAssistant, entry_id: str, uid_tpl: str
) -> str | None:
    reg = entity_registry.async_get(hass)
    return reg.async_get_entity_id("sensor", DOMAIN, uid_tpl.format(entry_id))


async def test_detergent_sensors_absent_without_dose_data(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Detergent sensors must not be registered when no program has dose values."""
    entry = await init_integration(
        hass,
        aioclient_mock,
        load_fixture("washing_machine/idle.json"),
        statistics_response=load_fixture("washing_machine/statistics.json"),
        extra_config_data={CONF_KEY_PROGRAMS: _PROGRAM_NO_DOSE},
    )
    assert (
        _detergent_entity_id(hass, entry.entry_id, UNIQUE_ID_WASH_LIQUID_DETERGENT)
        is None
    )
    assert (
        _detergent_entity_id(hass, entry.entry_id, UNIQUE_ID_WASH_POWDER_DETERGENT)
        is None
    )


async def test_detergent_sensors_present_with_dose_data(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Detergent sensors must be registered when catalog data includes dose values."""
    entry = await init_integration(
        hass,
        aioclient_mock,
        load_fixture("washing_machine/idle.json"),
        statistics_response=load_fixture("washing_machine/statistics.json"),
        extra_config_data={CONF_KEY_PROGRAMS: _PROGRAM_WITH_DOSE},
    )
    assert (
        _detergent_entity_id(hass, entry.entry_id, UNIQUE_ID_WASH_LIQUID_DETERGENT)
        is not None
    )
    assert (
        _detergent_entity_id(hass, entry.entry_id, UNIQUE_ID_WASH_POWDER_DETERGENT)
        is not None
    )


def _register_platform_after_sensors(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    platform: ModuleType,
    *sensor_unique_ids: str,
) -> None:
    """Wait for the real sensors' first states before loading the dependent platform."""
    registry = er.async_get(hass)
    remaining = set(sensor_unique_ids)
    sensors_added = asyncio.Event()
    setup_platform = platform.async_setup_entry

    @callback
    def on_state_changed(event):
        state = event.data["new_state"]
        if state is None:
            return
        entry = registry.async_get(state.entity_id)
        if entry is not None:
            for unique_id in sensor_unique_ids:
                if unique_id.format(entry.config_entry_id) == entry.unique_id:
                    remaining.discard(unique_id)
        if not remaining:
            sensors_added.set()

    unsubscribe = hass.bus.async_listen(EVENT_STATE_CHANGED, on_state_changed)

    async def setup_after_sensors(*args):
        try:
            async with asyncio.timeout(10):
                await sensors_added.wait()
        finally:
            unsubscribe()
        await setup_platform(*args)

    monkeypatch.setattr(platform, "async_setup_entry", setup_after_sensors)


async def test_delay_preview_updates_when_number_registers_after_sensor(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, monkeypatch, freezer
) -> None:
    """Changing the local delay refreshes the preview before the next device poll."""
    freezer.move_to("2026-12-23T12:00:00+00:00")
    _register_platform_after_sensors(
        hass, monkeypatch, candy_number, UNIQUE_ID_WASH_SCHEDULED_START
    )
    entry = await init_integration(
        hass,
        aioclient_mock,
        load_fixture("washing_machine/idle.json"),
        statistics_response=load_fixture("washing_machine/statistics.json"),
        extra_config_data={
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_PROGRAMS: _TEST_PROGRAMS,
        },
    )
    registry = er.async_get(hass)
    start_id = registry.async_get_entity_id(
        "sensor", DOMAIN, UNIQUE_ID_WASH_SCHEDULED_START.format(entry.entry_id)
    )
    delay_id = registry.async_get_entity_id(
        "number", DOMAIN, UNIQUE_ID_WASH_DELAY_NUMBER.format(entry.entry_id)
    )
    assert start_id is not None and delay_id is not None
    assert hass.states.get(start_id).state == "unavailable"
    calls = len(aioclient_mock.mock_calls)

    await hass.services.async_call(
        "number", "set_value", {"entity_id": delay_id, "value": 120}, blocking=True
    )
    await hass.async_block_till_done()

    assert float(hass.states.get(delay_id).state) == 120
    assert hass.states.get(start_id).state == "2026-12-23T14:00:00+00:00"
    assert len(aioclient_mock.mock_calls) == calls


@pytest.mark.parametrize("rename_select", [False, True], ids=["original", "renamed"])
async def test_program_recommendations_update_when_select_registers_after_sensors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, monkeypatch, rename_select
) -> None:
    """Changing the program updates both dose recommendations and capacity without a poll."""
    recommendations = {
        UNIQUE_ID_WASH_LIQUID_DETERGENT: "4/4",
        UNIQUE_ID_WASH_POWDER_DETERGENT: "4/4",
        UNIQUE_ID_WASH_CYCLE_CAPACITY: "8",
    }
    _register_platform_after_sensors(hass, monkeypatch, candy_select, *recommendations)
    entry = await init_integration(
        hass,
        aioclient_mock,
        load_fixture("washing_machine/idle.json"),
        statistics_response=load_fixture("washing_machine/statistics.json"),
        extra_config_data={
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_PROGRAMS: [*_PROGRAM_NO_DOSE, *_PROGRAM_WITH_DOSE],
        },
    )
    registry = er.async_get(hass)
    select_id = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_SELECT.format(entry.entry_id)
    )
    assert select_id is not None
    if rename_select:
        select_id = registry.async_update_entity(
            select_id, new_entity_id="select.wash_program_renamed"
        ).entity_id
        await hass.async_block_till_done()
    assert hass.states.get(select_id).state == "Rapid 14 Min."
    calls = len(aioclient_mock.mock_calls)
    states = {}
    for template, value in recommendations.items():
        entity_id = registry.async_get_entity_id(
            "sensor", DOMAIN, template.format(entry.entry_id)
        )
        assert entity_id is not None
        assert hass.states.get(entity_id).state == "unknown"
        states[entity_id] = value

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": select_id, "option": "Whites"},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert hass.states.get(select_id).state == "Whites"
    assert {eid: hass.states.get(eid).state for eid in states} == states
    assert len(aioclient_mock.mock_calls) == calls


async def test_poll_interval_resting_when_unreachable(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
):
    """Coordinator switches to 20 s interval when device becomes unreachable."""
    entry = await init_integration(
        hass, aioclient_mock, load_fixture("washing_machine/idle.json")
    )
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]

    with patch(
        "custom_components.vz_candy.client.CandyClient.status",
        side_effect=TimeoutError,
    ):
        await coordinator.async_refresh()
        await hass.async_block_till_done()

    assert coordinator.update_interval == SCAN_INTERVAL_RESTING
