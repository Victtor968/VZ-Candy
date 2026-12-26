"""Exercise local catalog identity through public HA forms, selectors and Start."""

from copy import deepcopy
import json
from unittest.mock import patch
from urllib.parse import parse_qs

from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.vz_candy import button, const as c
from custom_components.vz_candy.client import parse_wash_programs
from custom_components.vz_candy.client.codec import _xor_encrypt
from custom_components.vz_candy.provisioning import prepare_entry, validate_entry

from .test_cycle_preview import _program
from .test_release_guardrails import _press, _status
from .test_remote_button_guards import _writes
from .test_review_findings import _WRITE_URL, _get_state
from .test_setup import _CATALOG, _FORM, _KEY, _URL, configure, stub
from .test_write_entities_washing_machine import (
    _IDLE_JSON,
    _NFC_BATHROBE,
    _WD_MULTI_DRY_PROGRAMS,
    _init_full_control_custom,
)


def _form(programs, recipes=()):
    catalog = _CATALOG | {
        c.CONF_KEY_PROGRAMS: programs,
        c.CONF_KEY_DOWNLOADABLE_PROGRAMS: list(recipes),
    }
    return dict(_FORM, control=True, catalog=json.dumps(catalog))


async def _load(hass, http, form):
    stub(http)
    result = await configure(hass, form)
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.state is ConfigEntryState.LOADED and not _writes(http)
    return entry


async def _choose(hass, entry, uid, option):
    delay = uid == c.UNIQUE_ID_WASH_DELAY_NUMBER
    domain = "number" if delay else "select"
    entity = _get_state(hass, domain, uid, entry.entry_id)
    await hass.services.async_call(
        domain,
        "set_value" if delay else "select_option",
        {"entity_id": entity.entity_id, "value" if delay else "option": option},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert hass.states.get(entity.entity_id).state == str(option)


@pytest.mark.parametrize("duplicate", ["selector_position", r"selector_positi\u006fn"])
async def test_nested_catalog_key_never_overrides_selector(
    hass, aioclient_mock, duplicate
):
    form = _form([_program()])
    field = '"selector_position": "1"'
    assert form["catalog"].count(field) == 1
    form["catalog"] = form["catalog"].replace(field, field + f', "{duplicate}": "5"')
    result = await configure(hass, form)
    assert result["type"] == "form" and result["errors"] == {"base": "invalid"}
    assert not hass.config_entries.async_entries(c.DOMAIN)
    assert not aioclient_mock.mock_calls


@pytest.mark.parametrize(
    "row",
    [
        _program(""),
        _program("    "),
        _program("___"),
        _program("A" * 256),
        _program("UNKNOWN"),
        _program("Unavailable"),
        _program("Wash\x00"),
        dict(_program(), parameters={"selector_position": 5}),
    ],
)
async def test_invalid_identity_is_rejected_before_io(hass, aioclient_mock, row):
    form = _form([row])
    result = await configure(hass, form)
    assert result["type"] == "form" and result["errors"] == {"base": "invalid"}
    stored = prepare_entry(hass, _FORM) | json.loads(form["catalog"])
    with pytest.raises(ValueError, match="program"):
        validate_entry(hass, stored | {c.CONF_KEY_MODE: c.MODE_FULL_CONTROL})
    assert not aioclient_mock.mock_calls


async def test_limit_applies_to_display_label_after_removing_prefix(
    hass, aioclient_mock
):
    entry = await _load(hass, aioclient_mock, _form([_program("A" * 255)]))
    state = _get_state(hass, "select", c.UNIQUE_ID_WASH_PROGRAM_SELECT, entry.entry_id)
    assert state.state == "A" + "a" * 254 and state.attributes["options"] == [
        state.state
    ]


@pytest.mark.parametrize("reconfigure", [True, False])
@pytest.mark.parametrize(
    "bad",
    ["1e500", "-1e500", "[" * 2000 + "0" + "]" * 2000],
    ids=["large", "negative", "deep"],
)
async def test_unrepresentable_status_cannot_change_configuration(
    hass, aioclient_mock, reconfigure, bad
):
    entry = None
    if reconfigure:
        entry = await _load(hass, aioclient_mock, _FORM)
        previous = dict(entry.data)
    aioclient_mock.clear_requests()
    body = json.dumps(_status(PrCode="BAD")).replace('"BAD"', bad)
    aioclient_mock.get(_URL + "/http-read.json?encrypted=1", text=body)
    result = await configure(hass, _form([_program()]), entry)
    assert result["type"] == "form" and result["errors"] == {"base": "cannot_connect"}
    if entry:
        assert dict(entry.data) == previous
    else:
        assert not hass.config_entries.async_entries(c.DOMAIN)
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize(
    ("domain", "disabled"),
    [
        ("select", c.UNIQUE_ID_WASH_DRY_SELECT),
        ("select", c.UNIQUE_ID_WASH_SOIL_SELECT),
        ("select", c.UNIQUE_ID_WASH_SPIN_SELECT),
        ("select", c.UNIQUE_ID_WASH_TEMP_SELECT),
        ("select", c.UNIQUE_ID_WASH_PROGRAM_SELECT),
        ("sensor", c.UNIQUE_ID_WASH_PROGRAM_DESCRIPTION),
    ],
)
async def test_selection_survives_disabled_dependents(
    hass, aioclient_mock, domain, disabled
):
    entry = await _load(hass, aioclient_mock, _form(_WD_MULTI_DRY_PROGRAMS))
    registry = er.async_get(hass)
    uid = c.UNIQUE_ID_WASH_PROGRAM_DESCRIPTION.format(entry.entry_id)
    assert not registry.async_get_entity_id("select", c.DOMAIN, uid)
    eid = _get_state(hass, domain, disabled, entry.entry_id).entity_id
    registry.async_update_entity(eid, disabled_by=er.RegistryEntryDisabler.USER)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    for mode in ("drying", "washing"):
        await _choose(hass, entry, c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, mode)
        if disabled != c.UNIQUE_ID_WASH_PROGRAM_SELECT:
            program = _get_state(
                hass, "select", c.UNIQUE_ID_WASH_PROGRAM_SELECT, entry.entry_id
            )
            (other,) = [
                name for name in program.attributes["options"] if name != program.state
            ]
            await _choose(hass, entry, c.UNIQUE_ID_WASH_PROGRAM_SELECT, other)
    assert registry.async_get(eid).disabled and hass.states.get(eid) is None
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize(
    ("parent", "name", "kind"),
    [
        (1, "COTTONS", "D"),
        (1, "COTTONS", "WD"),
        (101, "HIGH_DRY", "D"),
        (102, "LOW_DRY", "D"),
    ],
)
async def test_nonwashing_parent_cannot_supply_a_recipe(
    hass, aioclient_mock, parent, name, kind
):
    # For parent 1 the lower-priority RESISTANT_COTTONS must not be used as a fallback.
    bad = _program(name, selector_position="16", program_type=kind)
    programs = [_program("RESISTANT_COTTONS"), bad]
    recipe = {"name": _NFC_BATHROBE.name, "position": 56, "parent": parent}
    form = _form(programs, [recipe])
    result = await configure(hass, form)
    assert result["errors"] == {"base": "invalid"} and not aioclient_mock.mock_calls
    # Simulate an already-resolved stale pair at dispatch. The selector still
    # uses the actual catalog, and the button must independently block the pair.
    stale = [(_NFC_BATHROBE, parse_wash_programs([bad])[0])]
    with patch.object(button, "resolve_downloadable_programs", return_value=stale):
        entry = await _init_full_control_custom(
            hass, aioclient_mock, _IDLE_JSON, json.loads(form["catalog"])
        )
    assert entry.state is ConfigEntryState.LOADED
    switch = _get_state(hass, "switch", c.UNIQUE_ID_WASH_NFC_SWITCH, entry.entry_id)
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": switch.entity_id}, blocking=True
    )
    await hass.async_block_till_done()
    selection = _get_state(
        hass, "select", c.UNIQUE_ID_WASH_PROGRAM_SELECT, entry.entry_id
    )
    label = _NFC_BATHROBE.category_prefixed(hass.config.language)
    assert label not in selection.attributes["options"]
    assert (
        parse_wash_programs(programs)[0].display_name in selection.attributes["options"]
    )
    hass.states.async_set(selection.entity_id, label)
    with pytest.raises(HomeAssistantError, match="Invalid additional recipe"):
        await _press(hass, entry)
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize("delay", [0, 120])
@pytest.mark.parametrize("target", ["iron_dry", "cupboard_dry"])
@pytest.mark.parametrize("shared", [True, False])
async def test_standalone_drying_requires_a_unique_wire_selector(
    hass, aioclient_mock, delay, target, shared
):
    programs = deepcopy(_WD_MULTI_DRY_PROGRAMS)
    if not shared:
        parameters = programs[-1]["program"]["command_parameters"]
        for item in parameters:
            setting = item["command_parameter"]
            if setting["name"] == "selector_position":
                setting["validation"] = "17"
    entry = await _load(hass, aioclient_mock, _form(programs))
    await _choose(hass, entry, c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, "drying")
    await _choose(hass, entry, c.UNIQUE_ID_WASH_DELAY_NUMBER, delay)
    client = hass.data[c.DOMAIN][entry.entry_id][c.DATA_KEY_CLIENT]
    aioclient_mock.get(_WRITE_URL, text=_xor_encrypt('{"response":"SUCCESS"}', _KEY))
    with patch.object(
        client, "send_washer_start", wraps=client.send_washer_start
    ) as start:
        labels = ("High Heat Dry", "Low Heat Dry") if shared else ("Low Heat Dry",)
        for label in labels:
            await _choose(hass, entry, c.UNIQUE_ID_WASH_PROGRAM_SELECT, label)
            await _choose(hass, entry, c.UNIQUE_ID_WASH_DRY_SELECT, target)
            assert not _writes(aioclient_mock)
            if shared:
                with pytest.raises(ServiceValidationError) as error:
                    await _press(hass, entry)
                assert error.value.translation_key == "ambiguous_drying_program"
                start.assert_not_awaited()
                assert not _writes(aioclient_mock)
            else:
                await _press(hass, entry)
                start.assert_awaited_once()
                (write,) = _writes(aioclient_mock)
                query = start.await_args.args[0]
                assert write[1].query["data"] == _xor_encrypt(query, _KEY)
                assert parse_qs(query, strict_parsing=True) == {
                    "Write": ["1"],
                    "Pa": ["0"],
                    "Sel": ["0"],
                    "PrNm": ["17"],
                    "Stm": ["0"],
                    "RecipeId": ["0"],
                    "CheckUpState": ["0"],
                    "Option": ["3" if target == "iron_dry" else "2"],
                    **({"DelMd": ["1"], "DelVl": ["2"]} if delay else {"StSt": ["1"]}),
                }
