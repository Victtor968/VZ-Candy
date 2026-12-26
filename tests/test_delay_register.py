"""Simulate an optional delay register first reported after installation."""

import json

from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.vz_candy import const as c

from .test_cycle_preview import _preview, _program
from .test_release_guardrails import _status
from .test_remote_button_guards import _writes
from .test_review_findings import _CBDO, _STATUS_URL, _get_state
from .test_write_entities_washing_machine import _init_full_control_custom


@pytest.mark.parametrize("leading", ["255", "absent", "24"])
async def test_delay_register_appearing_late(hass, aioclient_mock, leading):
    http = aioclient_mock
    first = _status(DelVal=leading)
    if leading == "absent":
        del first["statusLavatrice"]["DelVal"]
    entry = await _init_full_control_custom(hass, http, json.dumps(first), _CBDO)
    data = hass.data[c.DOMAIN][entry.entry_id]
    live = data[c.DATA_KEY_COORDINATOR]
    assert live.status_fresh and not _writes(http)
    first_delay = _get_state(hass, "sensor", c.UNIQUE_ID_WASH_DELAY, entry.entry_id)
    if leading == "255":
        assert float(first_delay.state) == 0
    else:
        assert first_delay.state == "unknown"
    http.clear_requests()
    http.get(_STATUS_URL, json=_status(MachMd="5", DelVal="2", RemTime="129", DryT="3"))
    for _ in range(2):
        await live.async_refresh()
        await hass.async_block_till_done()
    assert live.status_fresh and live.data.delay_value == 120
    assert (
        _get_state(
            hass, "sensor", c.UNIQUE_ID_WASH_ESTIMATED_DURATION, entry.entry_id
        ).state
        == "129"
    )
    assert not _writes(http)
    sensor_id = er.async_get(hass).async_get_entity_id(
        "sensor", c.DOMAIN, c.UNIQUE_ID_WASH_DELAY.format(entry.entry_id)
    )
    assert sensor_id is not None, "A new valid delay sample did not create its sensor"
    assert float(hass.states.get(sensor_id).state) == 120


@pytest.mark.parametrize("dose", ["0", "1", "4", "5", "255"])
async def test_doses_are_on_the_documented_scale(hass, aioclient_mock, dose):
    """Use the same catalog and selection for liquid and powder."""

    entry, read, _ = await _preview(
        hass,
        aioclient_mock,
        _program(liquid_detergent_dose=dose, powder_detergent_dose=dose),
    )
    for uid in (c.UNIQUE_ID_WASH_LIQUID_DETERGENT, c.UNIQUE_ID_WASH_POWDER_DETERGENT):
        if dose == "0":
            assert (
                er.async_get(hass).async_get_entity_id(
                    "sensor", c.DOMAIN, uid.format(entry.entry_id)
                )
                is None
            )
            continue
        assert read(uid) == (dose + "/4" if dose in {"1", "4"} else "unknown")
    assert not _writes(aioclient_mock)
