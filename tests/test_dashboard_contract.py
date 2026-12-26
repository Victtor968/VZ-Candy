"""Regression tests for the upgrade, selector collisions and dashboard behavior."""

from copy import deepcopy
from unittest.mock import patch

from homeassistant.helpers.template import Template
from homeassistant.setup import async_setup_component
import pytest

import custom_components.vz_candy as vz
from custom_components.vz_candy import const as c
from custom_components.vz_candy.client.model import _wire_integer
from custom_components.vz_candy.select import CandyWashProgramDescriptionSensor
from scripts.dashboard_compat import plan_dashboard, rapid_block

from .test_catalog_integrity import _choose, _form, _load
from .test_firmware import machine
from .test_release_guardrails import _status
from .test_remote_button_guards import _writes
from .test_review_findings import _PREPARE_URL, _STATISTICS_URL, _STATUS_URL, _get_state
from .test_write_entities_washing_machine import _WD_MULTI_DRY_PROGRAMS

_OLD = "select.description"
_NEW = "sensor.description"
_PROGRAM = "sensor.program"
_VIEW = {
    "cards": [
        {"entity": _OLD, "name": "Description"},
        {
            "type": "markdown",
            "content": """{% set live_program = states('sensor.program') %}
{% if cycle_state in ['Running','Paused'] and program_code == 4 and live_program == 'Rapid 14' %}
## Rapido · codice 4
_Candy indica Rapid 14 anche quando è stato selezionato Rapido 30._
{% else %}
## {{ live_program }}
{% endif %}""",
        },
    ]
}


@pytest.mark.parametrize(
    ("state", "position", "name", "flag", "expected"),
    [
        ("Running", 4, "4", True, True),
        ("Paused", 4, "4", True, True),
        ("Running", 4, "Rapid 14", False, True),
        ("Running", 4, "Rapid 30", False, False),
        ("Running", 6, "4", True, False),
        ("Idle", 4, "4", True, False),
        ("Running", 4, "4", False, False),
        ("Running", 4, "unavailable", True, False),
    ],
)
async def test_dashboard_render(hass, state, position, name, flag, expected):
    """Render the planned card with real HA template functions."""
    new = plan_dashboard(_VIEW, _OLD, _NEW, _PROGRAM)
    assert new["cards"][0] == {"entity": _NEW, "name": "Description"}
    assert _VIEW["cards"][0]["entity"] == _OLD
    hass.states.async_set(_PROGRAM, name, {"ambiguous_program": flag})
    rendered = Template(new["cards"][1]["content"], hass).async_render(
        {"program_code": position, "cycle_state": state}
    )
    assert ("Rapido · codice 4" in rendered) is expected
    if not expected:
        assert rendered.strip() == "## " + name


@pytest.mark.parametrize(
    "extra",
    [
        {"entity": _OLD},
        {"template": _OLD},
        {"entity": _OLD, "tap_action": {"action": "toggle"}},
    ],
)
def test_review_extra_reference(extra):
    view = deepcopy(_VIEW)
    view["cards"].append(extra)
    with pytest.raises(ValueError):
        plan_dashboard(view, _OLD, _NEW, _PROGRAM)
    with pytest.raises(ValueError):
        plan_dashboard(_VIEW, _OLD, _PROGRAM, _PROGRAM)
    with pytest.raises(ValueError):
        rapid_block("sensor.invalid'")


@pytest.mark.parametrize("shared", [True, False])
async def test_collision_visible_before_start(hass, aioclient_mock, shared):
    programs = deepcopy(_WD_MULTI_DRY_PROGRAMS)
    if not shared:
        for item in programs[-1]["program"]["command_parameters"]:
            setting = item["command_parameter"]
            if setting["name"] == "selector_position":
                setting["validation"] = "17"
    entry = await _load(hass, aioclient_mock, _form(programs))
    await _choose(hass, entry, c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, "drying")
    for label in ("Low Heat Dry", "High Heat Dry"):
        await _choose(hass, entry, c.UNIQUE_ID_WASH_PROGRAM_SELECT, label)
        state = _get_state(
            hass, "select", c.UNIQUE_ID_WASH_PROGRAM_SELECT, entry.entry_id
        )
        assert state.attributes.get("ambiguous_program", False) is shared
        assert state.attributes.get("start_blocked_reason") == (
            "ambiguous_drying_program" if shared else None
        )
    assert not _writes(aioclient_mock)


async def test_lost_description_recovered(hass, aioclient_mock):
    entry, _, live, _ = await machine(hass, aioclient_mock)
    entity = CandyWashProgramDescriptionSensor(live, entry)
    entity._seed_from_coordinator()
    previous = entity.native_value
    assert previous
    with patch.object(entity, "async_write_ha_state") as publish:
        with patch.object(live, "data", None):
            entity._handle_coordinator_update()
            assert entity.native_value is None and not entity.available
        entity._handle_coordinator_update()
        assert entity.native_value == previous and entity.available
        assert publish.call_count == 2
    assert not _writes(aioclient_mock)


async def test_cleanup_without_profile(hass, aioclient_mock):
    entry, _, _, _ = await machine(hass, aioclient_mock)
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, c.CONF_KEY_DEVICE_MODEL: "unrecognized"}
    )
    with patch.object(vz, "remember_start") as save:
        assert await hass.config_entries.async_unload(entry.entry_id)
        save.assert_not_called()
    assert entry.entry_id not in hass.data.get(c.DOMAIN, {})
    assert not _writes(aioclient_mock)


def test_decimal_fast_path_keeps_validation():
    for value in range(256):
        assert _wire_integer(str(value)) == value
    for value in ("+3", "-1", "0007", "256", "99999999"):
        assert _wire_integer(value) == int(value)
    for invalid in (False, True, 1.1, "١", " 0", "3.0", None, [], {}):
        with pytest.raises(ValueError):
            _wire_integer(invalid)


@pytest.mark.parametrize(
    ("mode", "expected", "notifications"),
    [
        ("2", "Running", 1),
        ("3", "Paused", 1),
        ("5", "Delayed start programmed", 0),
        ("1", "Idle", 0),
    ],
)
async def test_real_state_trigger_and_poll_contract(
    hass, aioclient_mock, mode, expected, notifications, tmp_path
):
    """Feed actual integration reads to an HA automation with a local event sink."""
    hass.config.config_dir = str(tmp_path)
    entry, _, live, _ = await machine(
        hass,
        aioclient_mock,
        MachMd=mode,
        PrPh="2" if mode in {"2", "3"} else "0",
        DelVal="2" if mode == "5" else "0",
    )
    state = _get_state(hass, "sensor", c.UNIQUE_ID_WASHER_DRYER, entry.entry_id)
    assert state.state == expected
    assert state.attributes["last_successful_read"]
    assert state.attributes["statistics_pending"] is False
    assert state.attributes["command_pending"] is False
    events = []
    hass.bus.async_listen("test_candy_done", events.append)
    automation = {
        "alias": "Test washer completion",
        "triggers": [
            {
                "trigger": "state",
                "entity_id": state.entity_id,
                "from": ["Running", "Paused"],
                "to": "Finished",
            }
        ],
        "actions": [{"event": "test_candy_done"}],
    }
    assert await async_setup_component(hass, "automation", {"automation": [automation]})
    await hass.async_block_till_done()
    for finished in ("7", "8"):
        aioclient_mock.clear_requests()
        aioclient_mock.get(_PREPARE_URL, json={"response": "SUCCESS"})
        aioclient_mock.get(
            _STATISTICS_URL,
            json={
                "statusCounters": {
                    "Temp0to30": 1200,
                    "DrySynt60": "8",
                    "DryCotton60": "4",
                }
            },
        )
        aioclient_mock.get(
            _STATUS_URL, json=_status(MachMd=finished, PrPh="5", RemTime="0")
        )
        await live.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(state.entity_id).state == "Finished"
        assert len(events) == notifications
        assert not _writes(aioclient_mock)
