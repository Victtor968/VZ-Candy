"""Verify that a queued Start still addresses the selected program and settings."""

import asyncio
from unittest.mock import patch

from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.vz_candy import const as c

from .test_catalog_integrity import _choose, _form, _load
from .test_firmware import machine
from .test_queued_writes import _at_limiter
from .test_release_guardrails import _press, _status
from .test_remote_button_guards import _writes
from .test_review_findings import _STATUS_URL, _WRITE_URL, _get_state
from .test_setup import configure
from .test_write_entities_washing_machine import (
    _COTTON,
    _IDLE_JSON,
    _NFC_BATHROBE,
    _NFC_TABLECLOTHS,
    _init_full_control_custom,
)


@pytest.mark.parametrize(
    "change",
    [
        {"Temp": "60"},
        {"SpinSp": "12"},
        {"SLevel": "3"},
        {"DryT": "2"},
        {"PrCode": "71"},
        {"RecipeId": "D_56"},
        {"FillR": "12"},
    ],
)
@pytest.mark.parametrize("delay", [0, 120])
async def test_poll_in_flight_at_start(hass, aioclient_mock, change, delay):
    """A read already holding the HTTP lock may complete after a Start press."""
    http = aioclient_mock
    entry, data, live, _ = await machine(hass, http)
    await _choose(hass, entry, c.UNIQUE_ID_WASH_DELAY_NUMBER, delay)
    http.get(_STATUS_URL, json=_status(**change))
    http.get(_WRITE_URL, text="SUCCESS")
    client = live.client
    queued = asyncio.Event()
    send = client.send_washer_start

    async def observe_start(query):
        queued.set()
        return await send(query)

    with patch.object(client, "send_washer_start", side_effect=observe_start):
        async with _at_limiter(client, live.async_refresh()) as poll:
            action = asyncio.create_task(_press(hass, entry))
            await asyncio.wait_for(queued.wait(), timeout=3)
            assert data[c.DATA_KEY_WRITE_PENDING] == 1 and not _writes(http)
        await poll
        if "FillR" in change:
            # A change in the water level alone does not affect the selection.
            await action
            (write,) = _writes(http)
            assert write[1].query["DelVl" if delay else "StSt"] == (
                "2" if delay else "1"
            )
        else:
            with pytest.raises(HomeAssistantError, match="command is unavailable"):
                await action
            assert not _writes(http) and not live.start_interlock.pending
    assert data[c.DATA_KEY_WRITE_PENDING] == 0


async def test_stop_still_targets_same_program_after_setting_change(
    hass, aioclient_mock
):
    entry, _, live, _ = await machine(hass, aioclient_mock, MachMd="2", PrPh="2")
    aioclient_mock.get(_STATUS_URL, json=_status())
    aioclient_mock.get(_WRITE_URL, text="SUCCESS")
    stop = _press(hass, entry, c.UNIQUE_ID_WASH_STOP_BUTTON)
    async with _at_limiter(live.client, stop) as action:
        live.data.temp = 60
    await action
    (write,) = _writes(aioclient_mock)
    assert write[1].query["StSt"] == "0" and write[1].query["PrNm"] == "1"


def _recipes():
    # Distinct localized labels, but both positions would generate RecipeId=D_56.
    params = {"parent": 1, "temperature": 40, "spin_speed": 1000, "soil_level": 2}
    return [
        dict(params, name=_NFC_BATHROBE.name, position=56),
        dict(params, name=_NFC_TABLECLOTHS.name, position="056"),
    ]


async def test_import_rejects_duplicate_recipe_id_before_io(hass, aioclient_mock):
    result = await configure(hass, _form([_COTTON], _recipes()))
    assert result["type"] == "form" and result["errors"] == {"base": "invalid"}
    assert not hass.config_entries.async_entries(c.DOMAIN)
    assert not aioclient_mock.mock_calls


async def test_unlisted_recipe_cannot_compete_for_recipe_id(hass, aioclient_mock):
    first, second = _recipes()
    second["name"] = "UNLISTED_DRY"
    await _load(hass, aioclient_mock, _form([_COTTON], [first, second]))
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize("delay", [0, 120])
async def test_stored_duplicate_recipe_ids_do_not_disable_standard_wash(
    hass, aioclient_mock, delay
):
    http = aioclient_mock
    entry = await _init_full_control_custom(
        hass, http, _IDLE_JSON, {c.CONF_KEY_DOWNLOADABLE_PROGRAMS: _recipes()}
    )
    switch = _get_state(hass, "switch", c.UNIQUE_ID_WASH_NFC_SWITCH, entry.entry_id)
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": switch.entity_id}, blocking=True
    )
    await _choose(hass, entry, c.UNIQUE_ID_WASH_DELAY_NUMBER, delay)
    uid = c.UNIQUE_ID_WASH_PROGRAM_SELECT
    original = _get_state(hass, "select", uid, entry.entry_id)
    http.get(_WRITE_URL, text="SUCCESS")
    for recipe in (_NFC_BATHROBE, _NFC_TABLECLOTHS):
        await _choose(hass, entry, uid, recipe.category_prefixed("en"))
        attrs = hass.states.get(original.entity_id).attributes
        assert attrs["ambiguous_program"] and "duration_minutes" not in attrs
        with pytest.raises(HomeAssistantError, match="Ambiguous recipe"):
            await _press(hass, entry)
        assert not _writes(http)
    await _choose(hass, entry, uid, original.state)
    await _press(hass, entry)
    (write,) = _writes(http)
    assert write[1].query["RecipeId"] == "0" and write[1].query["PrNm"] == "1"


async def test_legacy_recipe_id_cannot_describe_two_programs(hass, aioclient_mock):
    """A reported ID shared by two legacy recipes must not name either one."""
    http = aioclient_mock
    entry = await _init_full_control_custom(
        hass, http, _IDLE_JSON, {c.CONF_KEY_DOWNLOADABLE_PROGRAMS: _recipes()}
    )
    live = hass.data[c.DOMAIN][entry.entry_id][c.DATA_KEY_COORDINATOR]
    http.clear_requests()
    http.get(_STATUS_URL, json=_status(MachMd="2", PrPh="2", Pr="1", RecipeId="D_56"))
    await live.async_refresh()
    await hass.async_block_till_done()
    name = _get_state(hass, "sensor", c.UNIQUE_ID_WASH_PROGRAM, entry.entry_id)
    description = _get_state(
        hass, "sensor", c.UNIQUE_ID_WASH_PROGRAM_DESCRIPTION, entry.entry_id
    )
    assert name.state == "1" and name.attributes["ambiguous_program"]
    assert description.state == "unavailable"
    assert not _writes(http)
