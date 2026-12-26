"""Resolve localized names consistently from HA selection through actual writes."""

from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.vz_candy import const as c

from .test_cycle_preview import _program
from .test_remote_button_guards import _writes
from .test_review_findings import _STATUS_URL, _WRITE_URL, _get_state
from .test_write_entities_washing_machine import _IDLE_JSON, _init_full_control_custom

_LABEL = "Home Care - Bathrobe"


async def _catalog(hass, http, *, collision, duplicate_base=False, reverse=False):
    base = _program("RESISTANT_COTTONS", default_duration="70", max_cycle_capacity="8")
    other = _program(
        "HOME_CARE_-_BATHROBE" if collision else "OTHER",
        selector_position="5",
        default_duration="55",
        max_cycle_capacity="3",
    )
    other["position"] = 5
    if duplicate_base:
        other["name"] = base["name"]
    recipe = {
        "name": "DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_BATHROBE",
        "position": 56,
        "parent": 1,
        "temperature": 40,
        "spin_speed": 1000,
        "soil_level": 0,
        "options": 0,
        "steam": 0,
    }
    entry = await _init_full_control_custom(
        hass,
        http,
        _IDLE_JSON,
        {
            c.CONF_KEY_PROGRAM_LANGUAGE: "en",
            c.CONF_KEY_PROGRAMS: [other, base] if reverse else [base, other],
            c.CONF_KEY_DOWNLOADABLE_PROGRAMS: [recipe],
        },
    )

    def read(domain, uid):
        return _get_state(hass, domain, uid, entry.entry_id)

    async def call(domain, action, uid, **params):
        await hass.services.async_call(
            domain,
            action,
            {"entity_id": read(domain, uid).entity_id, **params},
            blocking=True,
        )
        await hass.async_block_till_done()

    await call("switch", "turn_on", c.UNIQUE_ID_WASH_NFC_SWITCH)
    http.get(_WRITE_URL, json={"response": "SUCCESS"})
    http.get(_STATUS_URL, text=_IDLE_JSON)
    assert not _writes(http)
    return read, call


@pytest.mark.parametrize("delay", [0, 120])
async def test_collision_never_writes_or_retargets(hass, aioclient_mock, delay):
    """Hiding a recipe must not turn its ambiguous label into a standard start."""
    read, call = await _catalog(hass, aioclient_mock, collision=True)
    uid = c.UNIQUE_ID_WASH_PROGRAM_SELECT
    original = read("select", uid).state
    assert original != _LABEL
    await call("number", "set_value", c.UNIQUE_ID_WASH_DELAY_NUMBER, value=delay)
    await call("select", "select_option", uid, option=_LABEL)
    for hide in (False, True):
        if hide:
            await call("switch", "turn_off", c.UNIQUE_ID_WASH_NFC_SWITCH)
        assert read("select", uid).state == _LABEL
        with pytest.raises(HomeAssistantError, match="Ambiguous program"):
            await call("button", "press", c.UNIQUE_ID_WASH_START_BUTTON)
        assert not _writes(aioclient_mock)
        attrs = read("select", uid).attributes
        assert attrs["ambiguous_program"] and "duration_minutes" not in attrs
        assert read("select", c.UNIQUE_ID_WASH_TEMP_SELECT).state == "unavailable"
        assert read("sensor", c.UNIQUE_ID_WASH_ESTIMATED_DURATION).state == "unknown"
        assert read("sensor", c.UNIQUE_ID_WASH_CYCLE_CAPACITY).state == "unknown"
        assert read("switch", "{0}-wash_option_acquaplus").state == "unavailable"

    await call("select", "select_option", uid, option=original)
    assert "ambiguous_program" not in read("select", uid).attributes
    assert read("sensor", c.UNIQUE_ID_WASH_CYCLE_CAPACITY).state == "8"
    assert read("switch", "{0}-wash_option_acquaplus").state == "off"
    assert not _writes(aioclient_mock)
    await call("button", "press", c.UNIQUE_ID_WASH_START_BUTTON)
    (write,) = _writes(aioclient_mock)
    query = write[1].query
    assert query["PrNm"] == "1" and query["RecipeId"] == "0"
    if delay:
        assert query["DelVl"] == "2" and "StSt" not in query
    else:
        assert query["StSt"] == "1" and "DelVl" not in query


@pytest.mark.parametrize(
    ("label", "selector", "recipe", "duration"),
    [(_LABEL, "1", "D_56", "70"), ("Other", "5", "0", "55")],
)
async def test_unique_labels_preserve_identity(
    hass, aioclient_mock, label, selector, recipe, duration
):
    """Unique standard and additional labels resolve to their own wire identities."""
    read, call = await _catalog(hass, aioclient_mock, collision=False)
    await call("select", "select_option", c.UNIQUE_ID_WASH_PROGRAM_SELECT, option=label)
    assert read("sensor", c.UNIQUE_ID_WASH_ESTIMATED_DURATION).state == duration
    assert not _writes(aioclient_mock)
    await call("button", "press", c.UNIQUE_ID_WASH_START_BUTTON)
    (write,) = _writes(aioclient_mock)
    query = write[1].query
    assert query["PrNm"] == selector and query["RecipeId"] == recipe
    if recipe == "D_56":
        assert query["SpdTgt"] == "10"


@pytest.mark.parametrize("reverse", [True, False])
async def test_unique_recipe_cannot_use_an_ambiguous_base(
    hass, aioclient_mock, reverse
):
    read, call = await _catalog(
        hass, aioclient_mock, collision=False, duplicate_base=True, reverse=reverse
    )
    uid = c.UNIQUE_ID_WASH_PROGRAM_SELECT
    assert read("select", uid).attributes["options"].count(_LABEL) == 1
    await call("select", "select_option", uid, option=_LABEL)
    with pytest.raises(HomeAssistantError, match="Ambiguous recipe"):
        await call("button", "press", c.UNIQUE_ID_WASH_START_BUTTON)
    assert not _writes(aioclient_mock)
    assert read("sensor", c.UNIQUE_ID_WASH_ESTIMATED_DURATION).state == "unknown"
