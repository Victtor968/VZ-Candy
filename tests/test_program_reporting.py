"""HA-boundary checks for untrusted noncommand integers and CBDO Rapid identification."""

import json

from homeassistant.config_entries import ConfigEntryState
import pytest

from custom_components.vz_candy import const as c

from .test_cycle_preview import _program
from .test_firmware import machine
from .test_release_guardrails import _status
from .test_remote_button_guards import _writes
from .test_review_findings import _STATUS_URL, _get_state
from .test_write_entities_washing_machine import _init_full_control_custom


@pytest.mark.parametrize(
    "kind",
    [
        "default_duration",
        "max_cycle_capacity",
        "remaining_time_soil_max",
        "FILL",
        "PROGRAM",
    ],
)
async def test_bad_optional(hass, aioclient_mock, kind):
    huge = "9" * 400
    args = {kind: huge}
    first = _status()
    if kind in {"FILL", "PROGRAM"}:
        args = {}
        first["statusLavatrice"]["FillR" if kind == "FILL" else "PrCode"] = huge
    if kind == "remaining_time_soil_max":
        args |= {
            "maximum_soil_level": "3",
            "minimum_soil_level": "1",
            "default_soil_level": "3",
        }
    entry = await _init_full_control_custom(
        hass,
        aioclient_mock,
        json.dumps(first),
        {c.CONF_KEY_PROGRAMS: [_program(**args)]},
    )
    assert entry.state is ConfigEntryState.LOADED
    assert _get_state(
        hass, "sensor", c.UNIQUE_ID_WASH_ESTIMATED_DURATION, entry.entry_id
    ).state in {"unknown", "49"}
    assert (
        _get_state(
            hass, "sensor", c.UNIQUE_ID_WASH_CYCLE_CAPACITY, entry.entry_id
        ).state
        == "unknown"
    )
    if kind == "FILL":
        state = _get_state(
            hass, "sensor", c.UNIQUE_ID_WASH_FILL_PERCENT, entry.entry_id
        )
        assert state.state in {"unknown", "unavailable"}
    if kind == "PROGRAM":
        attrs = _get_state(
            hass, "sensor", c.UNIQUE_ID_WASH_PROGRAM, entry.entry_id
        ).attributes
        assert "program_code" not in attrs
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize("code", ["0", "71", "136", None])
async def test_rapid(hass, aioclient_mock, code):
    programs = [
        _program(
            "RAPID_" + x,
            selector_position="4",
            minimum_soil_level=s,
            maximum_soil_level=s,
            default_soil_level=s,
        )
        for x, s in [("14", "1"), ("30", "2"), ("44", "3")]
    ]
    first = _status(Pr="4", MachMd="2", PrPh="2")
    if code is None:
        first["statusLavatrice"].pop("PrCode")
    else:
        first["statusLavatrice"]["PrCode"] = code
    entry = await _init_full_control_custom(
        hass, aioclient_mock, json.dumps(first), {c.CONF_KEY_PROGRAMS: programs}
    )
    state = _get_state(hass, "sensor", c.UNIQUE_ID_WASH_PROGRAM, entry.entry_id)
    assert state.state == "4" and state.attributes.get("ambiguous_program") is True
    assert not _writes(aioclient_mock)


async def test_description_tracks_appliance_changes_without_overwriting_idle_selection(
    hass, aioclient_mock
):
    """Program changes on the appliance must replace or clear the previous description."""
    http = aioclient_mock
    entry, _, live, _ = await machine(hass, http)

    def display(uid):
        return _get_state(hass, "sensor", uid, entry.entry_id).state

    uid = c.UNIQUE_ID_WASH_PROGRAM_DESCRIPTION
    before = display(uid)
    assert before != "unavailable"
    for position, code in (("7", "71"), ("254", "70")):
        http.clear_requests()
        http.get(
            _STATUS_URL, json=_status(MachMd="2", Pr=position, PrPh="2", PrCode=code)
        )
        await live.async_refresh()
        await hass.async_block_till_done()
        if position == "7":
            assert display(c.UNIQUE_ID_WASH_PROGRAM) == "Rapid 30 Min."
            assert display(uid) not in (before, "unavailable")
        else:
            assert (
                display(uid) == "unavailable"
                and display(c.UNIQUE_ID_WASH_PROGRAM) == "254"
            )
        assert not _writes(http)
