"""Protect alarm notices and sensor history against malformed and partial reports."""

from dataclasses import replace
import json
from unittest.mock import patch

from homeassistant.components.sensor import SensorExtraStoredData
from homeassistant.core import State
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    mock_restore_cache_with_extra_data,
)

import custom_components.vz_candy as vz
from custom_components.vz_candy import const as c
from custom_components.vz_candy.client.model import WashingMachineStatus

from .common import TEST_IP
from .test_firmware import machine
from .test_release_guardrails import _button
from .test_remote_button_guards import _writes
from .test_review_findings import _STATUS_URL, _get_state
from .test_write_entities_washing_machine import _IDLE_JSON, _add_stats_mocks


def _report(value):
    data = json.loads(_IDLE_JSON)
    if value is None:
        del data["statusLavatrice"]["Err"]
    else:
        data["statusLavatrice"]["Err"] = value
    return data


@pytest.mark.parametrize(
    "raw",
    [False, True, 0.0, 0.5, None, -1, 256, "-0", "+0", "٠", " 0", "256", "", []],
)
def test_invalid_error_word_never_becomes_a_clear_or_a_fault(raw):
    registers = json.loads(_IDLE_JSON)["statusLavatrice"]
    registers["Err"] = raw
    with pytest.raises(ValueError, match="Invalid washer error register"):
        WashingMachineStatus.from_json(registers)


@pytest.mark.parametrize("bad", [False, True, 0.5, -1, "256"])
async def test_bad_error_does_not_confirm_a_poll_or_clear_a_fault(
    hass, aioclient_mock, bad
):
    """Use the status endpoint and check both HA events and the freshness guard."""
    with (
        patch.object(vz, "pn_async_create") as create,
        patch.object(vz, "pn_async_dismiss") as dismiss,
    ):
        entry, _, coord, _ = await machine(hass, aioclient_mock, Err="11")
        initial = coord.last_successful_read
        assert create.call_count == 1 and "E11" in create.call_args.kwargs["title"]
        aioclient_mock.get(_STATUS_URL, json=_report(bad))
        await coord.async_refresh()
        assert not coord.last_update_success and not coord.status_fresh
        assert coord.last_successful_read == initial
        assert coord.data.error == 11
        cached = _get_state(hass, "sensor", c.UNIQUE_ID_WASH_ERROR, entry.entry_id)
        assert (
            cached.state == "11" and cached.attributes["error_code_source"] == "cached"
        )
        dismiss.assert_not_called()
        assert not _writes(aioclient_mock)
        aioclient_mock.clear_requests()
        aioclient_mock.get(_STATUS_URL, json=_report("000"))
        await coord.async_refresh()
        assert coord.status_fresh and coord.data.error == 0
        dismiss.assert_called_once_with(
            hass, c.NOTIF_ID_WASH_ERROR.format(entry.entry_id)
        )
        create.assert_called_once()
        assert not _writes(aioclient_mock)


async def test_listener_refuses_non_integer_clears_and_keeps_unknown_code_visible(
    hass, aioclient_mock
):
    """Invalid cached objects must also fail closed independently of the parser."""
    with (
        patch.object(vz, "pn_async_create") as create,
        patch.object(vz, "pn_async_dismiss") as dismiss,
    ):
        entry, _, coord, _ = await machine(hass, aioclient_mock, Err=11)
        original = coord.data
        for code in (False, 0.5, -1, None, 255, None):
            coord.async_set_updated_data(replace(original, error=code))
            dismiss.assert_not_called()
        create.assert_called_once()
        state = _get_state(hass, "sensor", c.UNIQUE_ID_WASH_ERROR, entry.entry_id)
        assert state.state == "255"
        assert state.attributes["firmware_code_interpretation"] == "unknown"
        assert state.attributes["error_code_source"] == "cached"
        coord.async_set_updated_data(replace(original, error=0))
        dismiss.assert_called_once_with(
            hass, c.NOTIF_ID_WASH_ERROR.format(entry.entry_id)
        )
        assert not _writes(aioclient_mock)


async def _restore(hass, http, stored, initial):
    entry = MockConfigEntry(
        domain=c.DOMAIN,
        data={
            c.CONF_KEY_DEVICE_MODEL: "CBDO485TWME/1-S",
            c.CONF_KEY_INTERFACE_TYPE: "3D_DUAL",
            c.CONF_KEY_USE_ENCRYPTION: False,
            "ip_address": TEST_IP,
        },
    )
    entry.add_to_hass(hass)
    entity = er.async_get(hass).async_get_or_create(
        "sensor",
        c.DOMAIN,
        c.UNIQUE_ID_WASH_ERROR.format(entry.entry_id),
        config_entry=entry,
    )
    meta = SensorExtraStoredData(native_value=stored, native_unit_of_measurement=None)
    mock_restore_cache_with_extra_data(
        hass, [(State(entity.entity_id, str(stored)), meta.as_dict())]
    )
    http.get(_STATUS_URL, json=_report(initial))
    _add_stats_mocks(http)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entity.entity_id, hass.data[c.DOMAIN][entry.entry_id][c.DATA_KEY_COORDINATOR]


@pytest.mark.parametrize("stored", [True, -1, 1.5, 256])
async def test_restore_rejects_malformed_error_metadata(hass, aioclient_mock, stored):
    entity_id, _ = await _restore(hass, aioclient_mock, stored, None)
    assert hass.states.get(entity_id).state == "unknown"
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize("initial", [None, "0"])
async def test_later_partial_reports_never_resurrect_a_restored_fault(
    hass, aioclient_mock, initial
):
    with (
        patch.object(vz, "pn_async_create") as create,
        patch.object(vz, "pn_async_dismiss") as dismiss,
    ):
        entity_id, coord = await _restore(hass, aioclient_mock, 11, initial)
        assert hass.states.get(entity_id).state == ("11" if initial is None else "0")
        create.assert_not_called()
        dismiss.assert_not_called()
        for code, expected in (
            (None, "11" if initial is None else "0"),
            (12, "12"),
            (None, "12"),
            ("255", "255"),
            (None, "255"),
            (0, "0"),
            (None, "0"),
        ):
            assert not _writes(aioclient_mock)
            aioclient_mock.clear_requests()
            aioclient_mock.get(_STATUS_URL, json=_report(code))
            await coord.async_refresh()
            state = hass.states.get(entity_id)
            assert state.state == expected
            assert ("error_code_source" in state.attributes) == (code is None)
            assert ("firmware_code_interpretation" in state.attributes) == (
                expected == "255"
            )
            if expected != "0":
                dismiss.assert_not_called()
        create.assert_called_once()
        assert "E12" in create.call_args.kwargs["title"]
        dismiss.assert_called_once()
        assert not _writes(aioclient_mock)


@pytest.mark.parametrize("conflict", [{"PrPh": "7"}, {"MachMd": "6"}])
async def test_error_phase_or_machine_state_prevents_false_clear(
    hass, aioclient_mock, conflict
):
    """Only clear a confirmed fault when the error indicators agree."""
    with (
        patch.object(vz, "pn_async_create") as create,
        patch.object(vz, "pn_async_dismiss") as dismiss,
    ):
        entry, _, coord, _ = await machine(hass, aioclient_mock, Err="11")
        conflict_report = _report("0")
        conflict_report["statusLavatrice"].update(conflict)
        aioclient_mock.get(_STATUS_URL, json=conflict_report)
        await coord.async_refresh()
        assert coord.data.error == 0
        state = _get_state(hass, "sensor", c.UNIQUE_ID_WASH_ERROR, entry.entry_id)
        assert state.state == "11" and state.attributes["error_code_source"] == "cached"
        create.assert_called_once()
        dismiss.assert_not_called()
        assert not _writes(aioclient_mock)
        aioclient_mock.clear_requests()
        aioclient_mock.get(_STATUS_URL, json=_report(0))
        await coord.async_refresh()
        state = hass.states.get(state.entity_id)
        assert state.state == "0" and "error_code_source" not in state.attributes
        dismiss.assert_called_once_with(
            hass, c.NOTIF_ID_WASH_ERROR.format(entry.entry_id)
        )
        assert not _writes(aioclient_mock)


@pytest.mark.parametrize("first", [None, "0", "255"])
async def test_reload_during_alarm_requires_one_consistent_clear(
    hass, aioclient_mock, first
):
    with (
        patch.object(vz, "pn_async_create") as create,
        patch.object(vz, "pn_async_dismiss") as dismiss,
    ):
        entry, _, _, _ = await machine(hass, aioclient_mock, Err="11")
        assert create.call_count == 1
        aioclient_mock.get(_STATUS_URL, json=_report(first))
        _add_stats_mocks(aioclient_mock)
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        coord = hass.data[c.DOMAIN][entry.entry_id][c.DATA_KEY_COORDINATOR]
        assert dismiss.call_count == int(first == "0")
        assert (_button(hass, entry).state == "unavailable") is (first != "0")
        assert not _writes(aioclient_mock)
        aioclient_mock.clear_requests()
        aioclient_mock.get(_STATUS_URL, json=_report("0"))
        await coord.async_refresh()
        await coord.async_refresh()
        dismiss.assert_called_once_with(
            hass, c.NOTIF_ID_WASH_ERROR.format(entry.entry_id)
        )
        assert _button(hass, entry).state != "unavailable"
        assert not _writes(aioclient_mock)
