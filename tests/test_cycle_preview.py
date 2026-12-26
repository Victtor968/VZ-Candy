"""Exercise cycle previews through HA with the CBDO fixed-duration catalog layout."""

from datetime import UTC, datetime, timedelta
import json
from unittest.mock import patch

from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.vz_candy import const as c

from .test_release_guardrails import _press
from .test_remote_button_guards import _writes
from .test_review_findings import _get_state
from .test_write_entities_washing_machine import _IDLE_JSON, _init_full_control_custom


def _program(name="SPECIAL_49", **parameters):
    # The CBDO catalog supplies three identical wash times and no default_duration.
    return {
        "name": f"DUAL_WM_WD_PROGRAM_NAME_{name}",
        "position": 1,
        "command_parameters": {
            "selector_position": "1",
            "selector_position_dry": "7",
            "program_type": "W",
            "default_temperature": "40",
            "maximum_temperature": "40",
            "default_spin_speed": "800",
            "maximum_spin_speed": "1400",
            "dry": "255",
            "available_options": "128",
            "minimum_soil_level": "0",
            "maximum_soil_level": "0",
            "default_soil_level": "0",
            "remaining_time_soil_min": "49",
            "remaining_time_soil_medium": "49",
            "remaining_time_soil_max": "49",
            **parameters,
        },
    }


async def _preview(hass, http, *programs):
    entry = await _init_full_control_custom(
        hass, http, _IDLE_JSON, {c.CONF_KEY_PROGRAMS: list(programs)}
    )

    def read(uid):
        return _get_state(hass, "sensor", uid, entry.entry_id).state

    async def choose(uid, option):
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
        assert not _writes(http)

    return entry, read, choose


async def test_special_49_estimate_then_firmware_then_cancellation(
    hass, aioclient_mock, freezer
):
    """Simulate a different firmware estimate to rule out a fixed reported duration."""
    freezer.move_to("2026-12-25T22:45:52+00:00")
    entry, read, choose = await _preview(hass, aioclient_mock, _program())
    await choose(c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, "wash_and_dry")
    await choose(c.UNIQUE_ID_WASH_TEMP_SELECT, "30")
    await choose(c.UNIQUE_ID_WASH_SPIN_SELECT, "1200")
    await choose(c.UNIQUE_ID_WASH_DRY_SELECT, "iron_dry")
    assert read(c.UNIQUE_ID_WASH_ESTIMATED_DURATION) == "129"
    assert read(c.UNIQUE_ID_WASH_SCHEDULED_FINISH) == "2026-12-26T00:54:52+00:00"
    await choose(c.UNIQUE_ID_WASH_DELAY_NUMBER, 120)
    assert read(c.UNIQUE_ID_WASH_ESTIMATED_DURATION) == "129"
    assert read(c.UNIQUE_ID_WASH_SCHEDULED_FINISH) == "2026-12-26T02:54:52+00:00"
    assert read(c.UNIQUE_ID_WASH_DELAY) == "0"

    runtime = hass.data[c.DOMAIN][entry.entry_id]

    async def report(**fields):
        data = json.loads(_IDLE_JSON)
        data["statusLavatrice"].update(fields)
        with patch.object(
            runtime[c.DATA_KEY_CLIENT], "fetch_raw_status", return_value=data
        ):
            await runtime[c.DATA_KEY_COORDINATOR].async_refresh()
            await hass.async_block_till_done()

    await report(
        MachMd="5", DelVal="2", RemTime="126", DryT="3", Temp="30", SpinSp="12"
    )
    assert read(c.UNIQUE_ID_WASH_DELAY) == "120"
    assert read(c.UNIQUE_ID_WASH_ESTIMATED_DURATION) == "126"
    assert read(c.UNIQUE_ID_WASH_SCHEDULED_FINISH) == "2026-12-26T02:51:52+00:00"

    await report(MachMd="1", DelVal="255", RemTime="49", DryT="0")
    assert read(c.UNIQUE_ID_WASH_DELAY) == "0"
    assert read(c.UNIQUE_ID_WASH_ESTIMATED_DURATION) == "129"
    assert read(c.UNIQUE_ID_WASH_SCHEDULED_FINISH) == "2026-12-26T02:54:52+00:00"
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize(
    ("target", "temperature", "spin", "minutes"),
    [
        ("iron_dry", "40", "800", 129),
        ("cupboard_dry", "40", "1200", 199),
        ("extra_dry", "30", "1200", 219),
        ("30_minutes", "30", "1200", 79),
        ("60_minutes", "30", "1200", 109),
        ("90_minutes", "30", "1200", 139),
        ("120_minutes", "30", "1200", 169),
    ],
)
async def test_special_49_target_changes(
    hass, aioclient_mock, freezer, target, temperature, spin, minutes
):
    """Use the observed totals, including distinct Iron Dry and timed 90 min."""
    freezer.move_to("2026-12-25T10:00:00+00:00")
    _, read, choose = await _preview(hass, aioclient_mock, _program())
    await choose(c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, "wash_and_dry")
    await choose(c.UNIQUE_ID_WASH_TEMP_SELECT, temperature)
    await choose(c.UNIQUE_ID_WASH_SPIN_SELECT, spin)
    await choose(c.UNIQUE_ID_WASH_DRY_SELECT, target)
    assert read(c.UNIQUE_ID_WASH_ESTIMATED_DURATION) == str(minutes)
    finish = datetime.fromisoformat(read(c.UNIQUE_ID_WASH_SCHEDULED_FINISH))
    assert finish == datetime.now(UTC) + timedelta(minutes=minutes)
    await choose(c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, "washing")
    assert read(c.UNIQUE_ID_WASH_ESTIMATED_DURATION) == "49"


@pytest.mark.parametrize(
    ("program", "expected"),
    [
        (_program(default_duration="55"), "145"),
        (_program(name="SPECIAL_49_MIN"), "139"),
        (_program(selector_position_dry="6"), "139"),
        (_program(remaining_time_soil_medium="0"), "unknown"),
        (_program(remaining_time_soil_max="59"), "unknown"),
        (
            _program(
                remaining_time_soil_min="255",
                remaining_time_soil_medium="255",
                remaining_time_soil_max="255",
            ),
            "unknown",
        ),
    ],
)
async def test_fixed_wash_duration_limits(hass, aioclient_mock, program, expected):
    """Preserve explicit defaults and avoid partial totals or translated-name matches."""
    _, read, choose = await _preview(hass, aioclient_mock, program)
    await choose(c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, "wash_and_dry")
    await choose(c.UNIQUE_ID_WASH_DRY_SELECT, "iron_dry")
    assert read(c.UNIQUE_ID_WASH_ESTIMATED_DURATION) == expected
    if expected == "unknown":
        assert read(c.UNIQUE_ID_WASH_SCHEDULED_FINISH) == "unavailable"


@pytest.mark.parametrize("by_label", [True, False], ids=["translated-name", "selector"])
async def test_ambiguous_program_has_no_preview(hass, aioclient_mock, by_label):
    """Neither an ambiguous selection nor an unresolved machine code identifies Special 49."""
    other = _program(name="SPECIAL_49_MIN" if by_label else "RAPID_14", pr_code="11")
    other["position"] = 2
    entry, read, choose = await _preview(hass, aioclient_mock, _program(), other)
    await choose(c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, "wash_and_dry")
    await choose(c.UNIQUE_ID_WASH_DRY_SELECT, "iron_dry")
    if not by_label:
        assert read(c.UNIQUE_ID_WASH_ESTIMATED_DURATION) == "129"
        program = _get_state(
            hass, "select", c.UNIQUE_ID_WASH_PROGRAM_SELECT, entry.entry_id
        )
        hass.states.async_set(program.entity_id, "unavailable")
        await hass.async_block_till_done()
    assert read(c.UNIQUE_ID_WASH_ESTIMATED_DURATION) == "unknown"
    assert read(c.UNIQUE_ID_WASH_SCHEDULED_FINISH) == "unavailable"
    assert not _writes(aioclient_mock)


async def test_rapid_30_timed_preview_uses_its_own_catalog(hass, aioclient_mock):
    """Rapid 30 shares position 4 with other Rapid programs on this catalog."""
    rapid = _program(
        "RAPID_30",
        selector_position="4",
        minimum_soil_level="2",
        maximum_soil_level="2",
        default_soil_level="9",
        remaining_time_soil_min="30",
        remaining_time_soil_medium="30",
        remaining_time_soil_max="30",
    )
    rapid["position"] = 5
    _, read, choose = await _preview(hass, aioclient_mock, rapid)
    await choose(c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, "wash_and_dry")
    await choose(c.UNIQUE_ID_WASH_DRY_SELECT, "90_minutes")
    assert read(c.UNIQUE_ID_WASH_ESTIMATED_DURATION) == "120"


@pytest.mark.parametrize(("default", "hot"), [("3", "90"), ("1", "60")])
async def test_duration_tracks_temperature_dependent_soil(
    hass, aioclient_mock, default, hot
):
    """The preview follows SLevTgt, including when Low is already the default."""
    program = _program(
        "COTTON",
        maximum_temperature="90",
        minimum_soil_level="1",
        maximum_soil_level="3",
        default_soil_level=default,
        remaining_time_soil_min="60",
        remaining_time_soil_medium="90",
        remaining_time_soil_max="120",
    )
    _, read, choose = await _preview(hass, aioclient_mock, program)
    await choose(c.UNIQUE_ID_WASH_SOIL_SELECT, "low")
    assert read(c.UNIQUE_ID_WASH_ESTIMATED_DURATION) == "60"
    await choose(c.UNIQUE_ID_WASH_TEMP_SELECT, "90")
    assert read(c.UNIQUE_ID_WASH_ESTIMATED_DURATION) == hot
    await choose(c.UNIQUE_ID_WASH_TEMP_SELECT, "40")
    assert read(c.UNIQUE_ID_WASH_ESTIMATED_DURATION) == "60"


async def test_hot_override_outside_range_has_no_estimate_or_write(
    hass, aioclient_mock
):
    """The range allows Low, yet excludes the Normal override at 90 °C."""
    program = _program(
        "COTTON",
        maximum_temperature="90",
        minimum_soil_level="0",
        maximum_soil_level="1",
        default_soil_level="0",
        remaining_time_soil_min="60",
    )
    entry, read, choose = await _preview(hass, aioclient_mock, program)
    await choose(c.UNIQUE_ID_WASH_SOIL_SELECT, "low")
    assert read(c.UNIQUE_ID_WASH_ESTIMATED_DURATION) == "60"
    await choose(c.UNIQUE_ID_WASH_TEMP_SELECT, "90")
    assert read(c.UNIQUE_ID_WASH_ESTIMATED_DURATION) == "unknown"
    assert read(c.UNIQUE_ID_WASH_SCHEDULED_FINISH) == "unavailable"
    with pytest.raises(HomeAssistantError, match="Invalid soil level"):
        await _press(hass, entry)
    assert not _writes(aioclient_mock)
