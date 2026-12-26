"""CBDO controls must tolerate partial catalog inputs without authorizing a command."""

from dataclasses import replace
import json
from unittest.mock import Mock, patch

from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.vz_candy import button, client, const as c, provisioning, select
from custom_components.vz_candy.client.model import WashingMachineWashProgram

from .test_firmware import machine
from .test_profile_edges import preset
from .test_remote_button_guards import _writes
from .test_review_findings import _get_state
from .test_setup import _CATALOG, _FORM, configure
from .test_write_entities_washing_machine import (
    _IDLE_JSON,
    _NFC_BATHROBE,
    _init_full_control_custom,
    _init_full_control_nfc,
)


@pytest.mark.parametrize("error", [RecursionError, OverflowError])
def test_decode_resource_error_is_a_catalog_failure(hass, error):
    """The JSON runtime may reject deep inputs with either resource error."""
    form = dict(_FORM, control=True, catalog=json.dumps(_CATALOG))
    with patch.object(client, "json", wraps=json) as decoder:
        decoder.loads.side_effect = error
        with pytest.raises(ValueError, match="decoder limits") as exc:
            provisioning.prepare_entry(hass, form)
        decoder.loads.assert_called_once_with(
            form["catalog"],
            object_pairs_hook=client._unique_fields,
            parse_float=client._finite_number,
            parse_constant=client._finite_number,
        )
    assert isinstance(exc.value.__cause__, error)


@pytest.mark.parametrize("raw", ["selector_position=1", [{"validation": 1}]])
async def test_malformed_selector_cannot_supply_a_command(hass, aioclient_mock, raw):
    """A missing field in either legacy layout is never a usable selector."""
    row = {"name": "RESISTANT_COTTONS", "position": 1, "command_parameters": raw}
    catalog = {**_CATALOG, c.CONF_KEY_PROGRAMS: [row]}
    form = dict(_FORM, control=True, catalog=json.dumps(catalog))
    result = await configure(hass, form)
    assert result["type"] == "form" and result["errors"] == {"base": "invalid"}
    assert not hass.config_entries.async_entries(c.DOMAIN)
    # Even a row already in memory has to pass the final write boundary.
    parsed = WashingMachineWashProgram.from_dict(row)
    assert parsed.selector_position == 0 and not parsed.dry_supported
    with pytest.raises(HomeAssistantError, match="Invalid catalog program"):
        button._build_dualtech_start_params(parsed, 0, 0, 0, 0, False, 0, 0, 120)
    assert not aioclient_mock.mock_calls


async def test_unmatched_running_program_cannot_offer_a_dry_target(
    hass, aioclient_mock
):
    """An incomplete list must not match an unrelated program by position."""
    entry, data, coord, _ = await machine(
        hass, aioclient_mock, Pr="7", PrCode="71", MachMd="2", DryT="3"
    )
    controls = select.CandyWashDrySelect(
        coord, entry, data[c.DATA_KEY_CLIENT], [preset(dry=1)], None
    )
    assert controls.options == ["no_dry"] and controls.current_option == "no_dry"
    with pytest.raises(ValueError, match="Invalid dry target"):
        await controls.async_select_option("iron_dry")
    assert not controls.available and not aioclient_mock.mock_calls


async def test_standalone_mode_selector_changes_locally(hass, aioclient_mock):
    """Changing type before the other selectors are linked cannot issue a write."""
    entry, data, coord, _ = await machine(hass, aioclient_mock)
    mode = select.CandyWashProgramTypeSelect(
        coord, entry, data[c.DATA_KEY_CLIENT], [preset()]
    )
    mode.hass = hass
    with patch.object(mode, "async_write_ha_state") as publish:
        await mode.async_select_option("wash_and_dry")
        assert mode.current_option == "wash_and_dry"
        with pytest.raises(ValueError, match="Invalid program type"):
            await mode.async_select_option("unsupported")
        assert mode.current_option == "wash_and_dry"
        publish.assert_called_once()
    assert not aioclient_mock.mock_calls


async def test_recipe_without_duration_resets_standard_controls(hass, aioclient_mock):
    """Exercise the recipe preview before a drying selector is linked."""
    entry = await _init_full_control_nfc(hass, aioclient_mock, _IDLE_JSON)
    data = hass.data[c.DOMAIN][entry.entry_id]
    coord = data[c.DATA_KEY_COORDINATOR]
    base = preset(
        selector_position=1, pr_code=136, default_duration=0, default_temperature=30
    )
    args = (coord, entry, data[c.DATA_KEY_CLIENT], [base])
    temp = select.WashTempSelect(*args)
    spin = select.WashSpinSelect(*args)
    soil = select.WashSoilSelect(*args)
    description = select.CandyWashProgramDescriptionSensor(coord, entry)
    program = select.WashProgramSelect(
        *args, temp, spin, soil, description, [(_NFC_BATHROBE, base)], None, None
    )
    for control in (program, temp, spin, soil, description):
        control.hass = hass
        control.async_write_ha_state = Mock()
    label = _NFC_BATHROBE.category_prefixed(hass.config.language)
    assert label in program.options
    await program.async_select_option(label)
    assert program.extra_state_attributes is None
    assert description.native_value == _NFC_BATHROBE.description("en")
    assert temp.current_option == "40" and not spin.available and not soil.available

    # A recipe label is not a standard program in the drying catalog.
    drying = select.CandyWashDrySelect(*args, None)
    drying.hass = hass
    drying.set_program_select(program)
    assert drying.options == ["no_dry"] and drying.current_option == "no_dry"

    await program.async_update_for_program_type("washing")
    assert program.current_option == label
    await program.async_select_option(base.localized_name(hass.config.language))
    assert temp.current_option == "30" and spin.available and soil.available
    assert description.native_value == base.localized_description("en")
    program._apply_selected_program(None)
    assert description.native_value is None
    assert not temp.available and not spin.available and not soil.available
    assert not _writes(aioclient_mock)


async def test_recipe_with_no_duration_has_no_finish_estimate(hass, aioclient_mock):
    """Exercise the actual HA service and dependency listeners with a sparse catalog."""
    base = {
        "name": "DUAL_WM_WD_PROGRAM_NAME_RESISTANT_COTTONS",
        "position": 1,
        "command_parameters": {
            "selector_position": 1,
            "pr_code": 136,
            "default_temperature": 40,
            "maximum_temperature": 90,
            "default_spin_speed": 800,
            "maximum_spin_speed": 1400,
            "default_duration": 0,
        },
    }
    recipe = {
        "name": _NFC_BATHROBE.name,
        "position": 56,
        "parent": 1,
        "temperature": 40,
        "spin_speed": 1000,
    }
    entry = await _init_full_control_custom(
        hass,
        aioclient_mock,
        _IDLE_JSON,
        {c.CONF_KEY_PROGRAMS: [base], c.CONF_KEY_DOWNLOADABLE_PROGRAMS: [recipe]},
    )
    nfc = _get_state(hass, "switch", c.UNIQUE_ID_WASH_NFC_SWITCH, entry.entry_id)
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": nfc.entity_id}, blocking=True
    )
    await hass.async_block_till_done()
    program = _get_state(
        hass, "select", c.UNIQUE_ID_WASH_PROGRAM_SELECT, entry.entry_id
    )
    label = _NFC_BATHROBE.category_prefixed(hass.config.language)
    assert label in program.attributes["options"]
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": program.entity_id, "option": label},
        blocking=True,
    )
    await hass.async_block_till_done()
    selected = hass.states.get(program.entity_id)
    assert selected.state == label and "duration_minutes" not in selected.attributes
    assert (
        _get_state(
            hass, "sensor", c.UNIQUE_ID_WASH_ESTIMATED_DURATION, entry.entry_id
        ).state
        == "unknown"
    )
    assert (
        _get_state(
            hass, "sensor", c.UNIQUE_ID_WASH_SCHEDULED_FINISH, entry.entry_id
        ).state
        == "unavailable"
    )
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize(("maximum", "expected"), [(3, 90), (1, None)])
async def test_recipe_preview_matches_allowed_hot_soil_target(
    hass, aioclient_mock, maximum, expected
):
    """A recipe can only preview the Low override if Normal is allowed."""
    entry = await _init_full_control_nfc(hass, aioclient_mock, _IDLE_JSON)
    data = hass.data[c.DOMAIN][entry.entry_id]
    coord = data[c.DATA_KEY_COORDINATOR]
    base = preset(
        selector_position=1,
        pr_code=136,
        maximum_temperature=90,
        minimum_soil_level=0,
        maximum_soil_level=maximum,
        default_soil_level=0,
        remaining_time_soil_min=60,
        remaining_time_soil_medium=90,
    )
    args = (coord, entry, data[c.DATA_KEY_CLIENT], [base])
    recipe = replace(_NFC_BATHROBE, temperature=90, soil_level=1)
    temp = select.WashTempSelect(*args)
    spin = select.WashSpinSelect(*args)
    soil = select.WashSoilSelect(*args)
    description = select.CandyWashProgramDescriptionSensor(coord, entry)
    program = select.WashProgramSelect(
        *args, temp, spin, soil, description, [(recipe, base)], None, None
    )
    for control in (program, temp, spin, soil, description):
        control.hass = hass
        control.async_write_ha_state = Mock()
    await program.async_select_option(recipe.category_prefixed(hass.config.language))
    assert program.extra_state_attributes == (
        {"duration_minutes": expected} if expected else None
    )
    description.update_for_program(replace(recipe, description_translations={}))
    assert not description.available and description.native_value is None
    assert not _writes(aioclient_mock)
