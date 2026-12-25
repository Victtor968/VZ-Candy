"""CBDO catalog fixtures exercise both stored entries and fresh imports."""

from copy import deepcopy
import json

from homeassistant.config_entries import ConfigEntryState
import pytest

from custom_components.vz_candy import button, const as c
from custom_components.vz_candy.client import (
    load_downloadable_programs,
    parse_wash_programs,
)
from custom_components.vz_candy.provisioning import prepare_entry, validate_entry

from .test_remote_button_guards import _writes
from .test_setup import _CATALOG, _FORM
from .test_write_entities_washing_machine import _IDLE_JSON, _init_full_control_custom


def program(position=1, **settings):
    return {
        "name": "WASH",
        "position": position,
        "command_parameters": {
            "selector_position": "1",
            "program_type": "W",
            **settings,
        },
    }


_ABSENT = {
    "minimum_soil_level": "255",
    "maximum_soil_level": "255",
    "default_soil_level": "255",
}
_PLACEHOLDER = program(
    0, selector_position="0", program_type="", selector_position_dry=""
)
_EXCLUDED = {
    "name": "UNLISTED_DRY",
    "position": "124",
    "parent": "102",
    "temperature": "255",
    "spin_speed": "255",
    "soil_level": "255",
}


async def load_catalog(hass, http, entries, recipes=()):
    raw = {
        c.CONF_KEY_PROGRAMS: entries,
        c.CONF_KEY_DOWNLOADABLE_PROGRAMS: list(recipes),
    }
    snapshot = deepcopy(raw)
    imported = prepare_entry(
        hass, dict(_FORM, control=True, catalog=json.dumps(_CATALOG | raw))
    )
    entry = await _init_full_control_custom(hass, http, _IDLE_JSON, raw)
    assert entry.state is ConfigEntryState.LOADED
    programs = parse_wash_programs(imported[c.CONF_KEY_PROGRAMS])
    assert programs == parse_wash_programs(entry.data[c.CONF_KEY_PROGRAMS])
    for data in (imported, entry.data):
        assert not load_downloadable_programs(data[c.CONF_KEY_DOWNLOADABLE_PROGRAMS])
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert raw == snapshot and not _writes(http)
    return programs


async def test_empty_optional_dry_selector_does_not_enable_drying(hass, aioclient_mock):
    (wash,) = await load_catalog(
        hass, aioclient_mock, [program(selector_position_dry="")]
    )
    assert wash.selector_position_dry is None and not wash.dry_supported


async def test_zero_dial_placeholder_is_never_selectable(hass, aioclient_mock):
    (wash,) = await load_catalog(hass, aioclient_mock, [_PLACEHOLDER, program()])
    assert wash.position == wash.selector_position == 1


@pytest.mark.parametrize("kind", ["D", "W"])
async def test_absent_soil_triplet_never_sets_a_target(hass, aioclient_mock, kind):
    (p,) = await load_catalog(
        hass, aioclient_mock, [program(program_type=kind, **_ABSENT)]
    )
    assert p.min_soil_level == p.max_soil_level == p.default_soil_level == 255
    assert p.is_dry == (kind == "D")
    soil = button.WashStartButton._soil_level(p, None)
    params = button._build_dualtech_start_params(
        p, 0, soil, 0, 0, False, 3 if p.is_dry else 0, 0, 120
    )
    assert "SLevTgt" not in params and "StSt" not in params and params["DelVl"] == 2


async def test_unlisted_recipe_with_absent_settings_stays_excluded(
    hass, aioclient_mock
):
    (wash,) = await load_catalog(hass, aioclient_mock, [program()], [_EXCLUDED])
    assert wash.is_wash and wash.position == 1


@pytest.mark.parametrize(
    ("entries", "recipes"),
    [
        ([_PLACEHOLDER], []),
        ([program(), program(0, selector_position="1", program_type="")], []),
        ([program(program_type="")], []),
        ([program(selector_position_dry=" ")], []),
        ([program(selector_position_dry=None)], []),
        ([program(selector_position_dry=False)], []),
        ([program(**(_ABSENT | {"minimum_soil_level": 1}))], []),
        ([program(**(_ABSENT | {"default_soil_level": 9}))], []),
        ([program(maximum_soil_level=4)], []),
        (
            [program()],
            [dict(_EXCLUDED, name="DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_CASHMERE")],
        ),
        ([program()], [dict(_EXCLUDED, name="")]),
        ([program()], [dict(_EXCLUDED, parent=256)]),
        ([program()], [dict(_EXCLUDED, options=True)]),
        ([program()], [dict(_EXCLUDED, temperature=30)]),
        ([program()], [dict(_EXCLUDED, spin_speed=255.0)]),
        ([program()], [dict(_EXCLUDED, soil_level=2)]),
    ],
)
async def test_exceptions_are_narrow_at_both_boundaries(
    hass, aioclient_mock, entries, recipes
):
    catalog = _CATALOG | {
        c.CONF_KEY_PROGRAMS: entries,
        c.CONF_KEY_DOWNLOADABLE_PROGRAMS: recipes,
    }
    with pytest.raises(ValueError):
        prepare_entry(hass, dict(_FORM, control=True, catalog=json.dumps(catalog)))
    stored = (
        prepare_entry(hass, _FORM) | catalog | {c.CONF_KEY_MODE: c.MODE_FULL_CONTROL}
    )
    with pytest.raises(ValueError):
        validate_entry(hass, stored)
    assert not aioclient_mock.mock_calls
