"""CBDO catalog boundaries, entity state transitions and wire safety."""

from dataclasses import replace
from unittest.mock import AsyncMock, Mock, patch

import aiohttp
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest

from custom_components.vz_candy import (
    binary_sensor,
    button,
    client,
    const as c,
    helpers,
    select,
    sensor,
    switch,
)
from custom_components.vz_candy.client.model import (
    MachineState,
    WasherDryerDryTarget as Target,
    WashingMachineWashProgram as Program,
    load_downloadable_programs,
)

from .common import TEST_IP
from .test_firmware import machine
from .test_remote_button_guards import _writes
from .test_review_findings import _STATUS_URL, _get_state
from .test_setup import _KEY
from .test_write_entities_washing_machine import (
    _IDLE_JSON,
    _NFC_BATHROBE,
    _PROGRAMS_WITH_OPTIONS,
    _add_stats_mocks,
    _init_full_control_custom,
    _init_full_control_nfc_dualtech,
)


def preset(name="COTTONS", **options):
    source = {
        "selector_position": 4,
        "maximum_temperature": 90,
        "default_temperature": 40,
        "maximum_spin_speed": 1400,
        "default_spin_speed": 800,
        "minimum_soil_level": 1,
        "maximum_soil_level": 3,
        "default_soil_level": 3,
        **options,
    }
    return Program.from_dict(
        {
            "name": name,
            "position": 1,
            "parameters": [{"name": k, "validation": v} for k, v in source.items()],
        }
    )


def test_catalog_recognizes_drying_without_unsafe_guessing():
    dry = preset("DRY_COTTON")
    assert dry.is_dry and not dry.is_wash
    assert replace(dry, program_type="").is_dry
    assert not replace(dry, program_type="").is_wash
    clean = preset("AUTO_CLEAN")
    assert clean.name == "AUTOCLEAN" and clean.is_wash and not clean.is_dry
    assert clean.display_name == clean.localized_name("en")
    assert helpers.is_dualtech("3D_DUAL") and not helpers.is_dualtech("DUAL")
    assert helpers.command_settling_delay("3D_DUAL") == 15


@pytest.mark.parametrize(
    ("spin", "expected"), [("MAX", None), ("800", 800), ("?", None)]
)
def test_download_catalog_ignores_unknown_and_invalid_rows(spin, expected):
    rec = {
        "name": "DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_CASHMERE",
        "position": "11",
        "temperature": "30",
        "parent": "?",
        "spin_speed": spin,
        "soil_level": None,
    }
    (p,) = load_downloadable_programs(
        [dict(rec, position="?"), dict(rec, name="UNKNOWN"), rec]
    )
    assert (p.position, p.temperature, p.parent, p.spin_speed) == (11, 30, 0, expected)
    assert p.resolve_soil_target(preset()) == 3
    assert p.resolve_soil_target(preset(default_soil_level=9)) == 1


@pytest.mark.parametrize("delay", [-60, 1, 45, 59, 61, 1439, 1440])
def test_bad_delays_must_never_trigger_immediate_launch(delay):
    with pytest.raises(ValueError, match="delay"):
        button._build_dualtech_start_params(preset(), 30, 1, 800, 0, False, 0, 0, delay)


@pytest.mark.parametrize(
    ("temp", "soil", "level"), [(30, 9, 1), (90, 1, 2), (60, 2, 2)]
)
def test_confirm_exact_wire_fields_for_changed_settings(temp, soil, level):
    params = button._build_dualtech_start_params(
        preset(dry=1),
        temp,
        soil,
        1200,
        2,
        False,
        3,
        0,
        120,
        use_combined_dry_parameter=True,
    )
    assert params == {
        "Write": 1,
        "Pa": 0,
        "Sel": 0,
        "PrNm": 4,
        "DelMd": 1,
        "DelVl": 2,
        "TmpTgt": temp,
        "TmpDf": 40,
        "SLevTgt": level,
        "SpdTgt": 12,
        "SpdDef": 8,
        "OptMsk": 2,
        "Stm": 0,
        "Dry": 3,
        "RecipeId": 0,
        "CheckUpState": 0,
    }


async def test_transport_refuses_writes_by_default(hass, aioclient_mock):
    api = client.CandyClient(
        async_get_clientsession(hass), TEST_IP, _KEY, True, "3D_DUAL"
    )
    with pytest.raises(PermissionError):
        await api.send_washer_start("Write=1&StSt=1")
    with pytest.raises(PermissionError):
        await api.send_command("Write=1&StSt=0")
    assert not aioclient_mock.mock_calls


async def test_failed_connection_is_not_replayed(hass, aioclient_mock):
    entry, data, _, _ = await machine(hass, aioclient_mock)
    entity = _get_state(hass, "button", c.UNIQUE_ID_WASH_START_BUTTON, entry.entry_id)
    with (
        patch.object(
            data[c.DATA_KEY_CLIENT],
            "send_washer_start",
            new_callable=AsyncMock,
            side_effect=aiohttp.ClientConnectorError(Mock(), OSError("offline")),
        ) as send,
        pytest.raises(HomeAssistantError, match="Cannot connect"),
    ):
        await hass.services.async_call(
            "button", "press", {"entity_id": entity.entity_id}, blocking=True
        )
    send.assert_awaited_once()
    assert data[c.DATA_KEY_WRITE_PENDING] == 0 and not _writes(aioclient_mock)


async def test_empty_telemetry_never_advertises_control(hass, aioclient_mock):
    entry, data, coord, _ = await machine(hass, aioclient_mock)
    readings = []
    with patch.object(coord, "data", None):
        for platform in (select, button, switch):
            await platform.async_setup_entry(hass, entry, readings.extend)
        assert not readings
        assert (
            binary_sensor.CandyWashRemoteControlBinarySensor(coord, entry).is_on is None
        )
        assert sensor.CandyWashDryTargetSensor(coord, entry).native_value is None
        assert sensor.CandyWashCycleStatusSensor(
            coord, entry
        ).extra_state_attributes == {"physical_phase_reliable": False}


@pytest.mark.parametrize(
    ("kind", "support", "expected"),
    [
        ("D", True, "drying"),
        ("WD", True, "wash_and_dry"),
        ("W", False, "washing"),
        ("W", True, "wash_and_dry"),
    ],
)
async def test_program_inference_and_drying(
    hass, aioclient_mock, kind, support, expected
):
    entry, data, coord, _ = await machine(hass, aioclient_mock)
    program = preset(program_type=kind, dry=int(support))
    coord.data.program = 4
    args = (coord, entry, data[c.DATA_KEY_CLIENT], [program])
    mode = select.CandyWashProgramTypeSelect(*args)
    dry = select.CandyWashDrySelect(*args, None)
    coord.data.dry_target = Target.IRON_DRY if support else Target.NO_DRY
    assert dry._active_program_type() == expected
    for phase in (MachineState.IDLE, MachineState.RUNNING):
        coord.data.machine_state = phase
        assert mode.current_option == expected
        assert dry.current_option == ("iron_dry" if support else "no_dry")
    coord.data.dry_target = Target.COOLDOWN
    assert dry.current_option in dry.options
    assert dry.current_option != "cooldown"


async def test_cascading_choices_clear_stale_inputs(hass, aioclient_mock):
    entry, data, coord, _ = await machine(hass, aioclient_mock)
    controls = []
    await select.async_setup_entry(hass, entry, controls.extend)
    for ent in controls:
        ent.hass = hass
        ent.async_write_ha_state = Mock()

    def get(kind):
        return next(x for x in controls if isinstance(x, kind))

    mode = get(select.CandyWashProgramTypeSelect)
    dry = get(select.CandyWashDrySelect)
    program = get(select.WashProgramSelect)
    assert all(
        not isinstance(x, select.CandyWashProgramDescriptionSensor) for x in controls
    )
    desc = select.program_description(hass, coord, entry)
    assert desc is program._description_sensor
    with pytest.raises(ValueError, match="type"):
        await mode.async_select_option("invalid")
    with pytest.raises(ValueError, match="dry target"):
        await dry.async_select_option("invalid")
    with pytest.raises(ValueError, match="type"):
        dry.update_for_program_type("invalid")
    await mode.async_select_option("washing")
    await mode.async_select_option("washing")
    assert dry.current_option == "no_dry"
    mode.set_program_select(None)
    await mode.async_select_option("wash_and_dry")
    dry.update_for_program(preset(dry=1))
    dry.update_for_program_type("wash_and_dry")
    assert dry.current_option == "cupboard_dry"
    await dry.async_select_option("iron_dry")
    dry.update_for_program(preset(dry=0))
    assert dry.current_option == "no_dry"
    program._apply_selected_program(None)
    assert desc.native_value is None
    with patch.object(desc, "async_write_ha_state") as publish:
        desc._handle_coordinator_update()
        publish.assert_called_once()
    coord.data.program = 254
    for typ, option in (
        (select.WashTempSelect, "30"),
        (select.WashSpinSelect, "800"),
        (select.WashSoilSelect, "low"),
    ):
        assert get(typ).current_option is None
        control = typ(coord, entry, data[c.DATA_KEY_CLIENT], [preset()])
        control.hass = hass
        control.async_write_ha_state = Mock()
        assert control.current_option is None
        coord.data.program = 4
        assert option in control.options
        await control.async_select_option(option)
        assert control.current_option == option
        coord.data.program = 254
    temp = get(select.WashTempSelect)
    (recipe,) = load_downloadable_programs(
        [
            {
                "name": "DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_CASHMERE",
                "position": 1,
                "temperature": 20,
            }
        ]
    )
    temp.update_for_program(recipe)
    await temp.async_select_option("90")
    assert temp.current_option == "20"


async def test_switch_uses_selector_only_when_it_is_known(hass, aioclient_mock):
    entry, data, coord, _ = await machine(hass, aioclient_mock)
    steam = switch.WashSteamSwitch(coord, entry, data[c.DATA_KEY_CLIENT], [preset()])
    steam.hass = hass
    eid = _get_state(
        hass, "select", c.UNIQUE_ID_WASH_PROGRAM_SELECT, entry.entry_id
    ).entity_id
    hass.states.async_set(eid, "unavailable")
    coord.data.program_code = None
    coord.data.program = 4
    assert steam._active_program().name == "COTTONS"
    coord.data.program = 254
    assert steam._active_program() is None


@pytest.mark.parametrize(
    ("key", "value", "msg"),
    [
        (c.UNIQUE_ID_WASH_TEMP_SELECT, "twenty", "temperature"),
        (c.UNIQUE_ID_WASH_TEMP_SELECT, "100", "temperature"),
        (c.UNIQUE_ID_WASH_SPIN_SELECT, "bad", "spin"),
        (c.UNIQUE_ID_WASH_SPIN_SELECT, "1499", "spin"),
        (c.UNIQUE_ID_WASH_SOIL_SELECT, "extreme", "soil"),
        (c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, "unavailable", "Inconsistent"),
        (c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, "drying", "Inconsistent"),
        (c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, "wash_and_dry", "Unsupported combined"),
        (c.UNIQUE_ID_WASH_DRY_SELECT, "iron_dry", "Inconsistent"),
    ],
)
async def test_bad_select_state_cannot_issue_a_command(
    hass, aioclient_mock, key, value, msg
):
    entry, data, _, _ = await machine(hass, aioclient_mock)
    state = _get_state(hass, "select", key, entry.entry_id)
    hass.states.async_set(state.entity_id, value)
    await hass.async_block_till_done()
    btn = _get_state(hass, "button", c.UNIQUE_ID_WASH_START_BUTTON, entry.entry_id)
    with pytest.raises(HomeAssistantError, match=msg):
        await hass.services.async_call(
            "button", "press", {"entity_id": btn.entity_id}, blocking=True
        )
    assert not _writes(aioclient_mock) and not data.get(c.DATA_KEY_WRITE_PENDING)


async def test_no_get_after_reload_does_not_restore_remote_control(
    hass, aioclient_mock
):

    entry, _, _, _ = await machine(hass, aioclient_mock)
    aioclient_mock.get(_STATUS_URL, json={"response": "NO GET"})
    _add_stats_mocks(aioclient_mock)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    coord = hass.data[c.DOMAIN][entry.entry_id][c.DATA_KEY_COORDINATOR]
    assert coord.status_age is None and not coord.status_confirmed
    assert not coord.status_fresh and not coord.data.remote_control
    assert (
        _get_state(hass, "button", c.UNIQUE_ID_WASH_START_BUTTON, entry.entry_id).state
        == "unavailable"
    )
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize(
    "kind", ["unavailable", "unregistered", "mode_removed", "missing_state"]
)
async def test_loss_of_selection_cannot_start_wrong_cycle(hass, aioclient_mock, kind):
    entry, data, _, _ = await machine(hass, aioclient_mock)

    def select_id(template):
        return _get_state(hass, "select", template, entry.entry_id).entity_id

    mode = select_id(c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT)
    dry = select_id(c.UNIQUE_ID_WASH_DRY_SELECT)
    if kind == "mode_removed":
        er.async_get(hass).async_remove(mode)
    else:
        hass.states.async_set(mode, "wash_and_dry")
        if kind == "unavailable":
            hass.states.async_set(dry, "unavailable")
        elif kind == "missing_state":
            hass.states.async_remove(dry)
        else:
            er.async_get(hass).async_remove(dry)
    await hass.async_block_till_done()
    btn = _get_state(hass, "button", c.UNIQUE_ID_WASH_START_BUTTON, entry.entry_id)
    with pytest.raises(HomeAssistantError, match="Inconsistent|Unsupported"):
        await hass.services.async_call(
            "button", "press", {"entity_id": btn.entity_id}, blocking=True
        )
    assert not _writes(aioclient_mock) and not data.get(c.DATA_KEY_WRITE_PENDING)


@pytest.mark.parametrize(
    "problem", ["options", "ambiguous", "hidden", "extra_combined"]
)
async def test_respect_catalog_boundaries(hass, aioclient_mock, problem):
    if problem == "extra_combined":
        entry = await _init_full_control_nfc_dualtech(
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
        mode = _get_state(
            hass, "select", c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, entry.entry_id
        )
        hass.states.async_set(mode.entity_id, "wash_and_dry")
    else:
        programs = list(_PROGRAMS_WITH_OPTIONS)
        if problem == "ambiguous":
            programs.append(programs[0])
        if problem == "hidden":
            programs.append(
                {
                    "name": "AUTOCLEAN",
                    "position": 11,
                    "parameters": {"selector_position": 9},
                }
            )
        entry = await _init_full_control_custom(
            hass, aioclient_mock, _IDLE_JSON, {c.CONF_KEY_PROGRAMS: programs}
        )
        if problem == "hidden":
            name = preset("AUTOCLEAN").localized_name(hass.config.language)
            program = _get_state(
                hass, "select", c.UNIQUE_ID_WASH_PROGRAM_SELECT, entry.entry_id
            )
            hass.states.async_set(program.entity_id, name)
            assert name not in program.attributes["options"]
    btn = _get_state(hass, "button", c.UNIQUE_ID_WASH_START_BUTTON, entry.entry_id)
    if problem == "options":
        prewash = _get_state(
            hass, "switch", c.UNIQUE_ID_WASH_OPTION_PREWASH, entry.entry_id
        )
        await hass.services.async_call(
            "switch", "turn_on", {"entity_id": prewash.entity_id}, blocking=True
        )
        with patch.object(
            client.CandyClient, "send_command", new_callable=AsyncMock
        ) as send:
            await hass.services.async_call(
                "button", "press", {"entity_id": btn.entity_id}, blocking=True
            )
        send.assert_awaited_once()
        assert "&OptMsk=1&" in send.await_args.args[0]
    else:
        msg = {
            "ambiguous": "Ambiguous program",
            "hidden": "Maintenance",
            "extra_combined": "Downloadable recipes",
        }[problem]
        with pytest.raises(HomeAssistantError, match=msg):
            await hass.services.async_call(
                "button", "press", {"entity_id": btn.entity_id}, blocking=True
            )
        assert not _writes(aioclient_mock)


@pytest.mark.parametrize(
    ("scenario", "expected"),
    [
        ("duplicate", "Ambiguous recipe"),
        ("overspeed", "Invalid additional recipe"),
        ("heat", "Invalid additional recipe"),
        ("options", "Invalid additional recipe"),
    ],
)
async def test_bad_extra_recipe_never_sent(hass, aioclient_mock, scenario, expected):
    entry = await _init_full_control_nfc_dualtech(
        hass, aioclient_mock, _IDLE_JSON, "3D_DUAL"
    )
    data = hass.data[c.DOMAIN][entry.entry_id]
    select_entity = _get_state(
        hass, "select", c.UNIQUE_ID_WASH_PROGRAM_SELECT, entry.entry_id
    )
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": select_entity.entity_id, "option": "Home Care - Bathrobe"},
        blocking=True,
    )
    base = preset()
    fields = {
        "duplicate": {},
        "overspeed": {"spin_speed": 2200},
        "heat": {"temperature": 120},
        "options": {"options": -1},
    }
    recipes = [(replace(_NFC_BATHROBE, **fields[scenario]), base)]
    if scenario == "duplicate":
        recipes.append((replace(_NFC_BATHROBE, position=57), base))
    press = button.WashStartButton(
        data[c.DATA_KEY_COORDINATOR], entry, data[c.DATA_KEY_CLIENT], [base], recipes
    )
    press.hass = hass
    with pytest.raises(HomeAssistantError, match=expected):
        await press.async_press()
    assert not _writes(aioclient_mock)
