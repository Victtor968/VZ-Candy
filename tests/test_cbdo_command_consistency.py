"""Reproduce contradictory telemetry, reloads and UI changes during submission."""

from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vz_candy import const as c
from custom_components.vz_candy.sensor import _move_legacy_description

from .common import TEST_IP
from .test_firmware import machine
from .test_queued_writes import _at_limiter
from .test_release_guardrails import _blocked, _button, _press, _status
from .test_remote_button_guards import _writes
from .test_review_findings import (
    _CBDO,
    _FULL_CONTROL,
    _STATUS_URL,
    _WRITE_URL,
    _get_state,
)
from .test_write_entities_washing_machine import _add_stats_mocks


@pytest.mark.parametrize("phase", ["1", "2", "3", "4", "6", "8", "9", "10"])
async def test_idle_while_active_waits_for_clean_read(hass, aioclient_mock, phase):
    """Do not infer that the program stopped solely from MachMd=1."""
    http = aioclient_mock
    entry, _, live, _ = await machine(hass, http, PrPh=phase)
    assert live.status_fresh
    http.get(_WRITE_URL, text="SUCCESS")
    http.get(_STATUS_URL, json=_status())
    await _blocked(hass, entry, http)
    await live.async_refresh()
    await _press(hass, entry)
    (start,) = _writes(http)
    assert start[1].query["StSt"] == "1"


@pytest.mark.parametrize("indicator", [{"PrPh": "7"}, {"MachMd": "6"}])
@pytest.mark.parametrize("code", ["0", "255"])
async def test_alarm_latched_across_reload_until_unambiguous_zero(
    hass, aioclient_mock, indicator, code
):
    """Both fault registers override a zero or an unknown numeric code."""
    http = aioclient_mock
    entry, _, live, _ = await machine(hass, http, Err=code, **indicator)
    assert live.start_interlock.fault_active
    await _blocked(hass, entry, http)
    for phase in ("2", "255"):
        http.clear_requests()
        http.get(_STATUS_URL, json=_status(PrPh=phase, Err="0"))
        await live.async_refresh()
        assert live.start_interlock.fault_active
    http.clear_requests()
    http.get(_STATUS_URL, json=_status(Err="255"))
    _add_stats_mocks(http)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    current = hass.data[c.DOMAIN][entry.entry_id][c.DATA_KEY_COORDINATOR]
    assert current is not live and current.status_fresh
    await _blocked(hass, entry, http)
    assert not _writes(http)
    http.clear_requests()
    http.get(_STATUS_URL, json=_status(Err="0"))
    await current.async_refresh()
    assert _button(hass, entry).state != "unavailable"
    assert not current.start_interlock.fault_active


@pytest.mark.parametrize("delay", [0, 120])
async def test_uneditable_during_start_but_editable_afterward(
    hass, aioclient_mock, delay
):
    """HA must display the submitted settings while the write waits for its slot."""
    http = aioclient_mock
    entry, _, live, _ = await machine(hass, http)
    http.get(_STATUS_URL, json=_status())
    http.get(_WRITE_URL, text="SUCCESS")

    def get(domain, template):
        return _get_state(hass, domain, template, entry.entry_id)

    async def set_value(domain, action, uid, **params):
        await hass.services.async_call(
            domain,
            action,
            {"entity_id": get(domain, uid).entity_id, **params},
            blocking=True,
        )

    number = c.UNIQUE_ID_WASH_DELAY_NUMBER
    await set_value("number", "set_value", number, value=delay)
    async with _at_limiter(live.client, _press(hass, entry)) as task:
        for domain, action, uid, params in (
            ("number", "set_value", number, {"value": 120 - delay}),
            ("switch", "turn_on", c.UNIQUE_ID_WASH_NFC_SWITCH, {}),
            ("select", "select_option", c.UNIQUE_ID_WASH_TEMP_SELECT, {"option": "30"}),
        ):
            before = get(domain, uid).state
            assert before not in ("unknown", "unavailable")
            with pytest.raises(ServiceValidationError) as error:
                await set_value(domain, action, uid, **params)
            assert error.value.translation_key == "command_in_progress"
            assert get(domain, uid).state == before
            assert not _writes(http)
    await task
    (start,) = _writes(http)
    query = start[1].query
    if delay:
        assert query["DelVl"] == "2" and "StSt" not in query
    else:
        assert query["StSt"] == "1" and "DelVl" not in query
    await set_value("number", "set_value", number, value=120 - delay)
    assert float(get("number", number).state) == 120 - delay


@pytest.mark.parametrize("disabled", [True, False])
async def test_legacy_description_replaced_once(hass, aioclient_mock, disabled):
    """The unique ID and settings survive the correction of the entity domain."""
    http = aioclient_mock
    entry = MockConfigEntry(
        domain=c.DOMAIN,
        data=_CBDO
        | _FULL_CONTROL
        | {"ip_address": TEST_IP, c.CONF_KEY_USE_ENCRYPTION: False},
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    uid = c.UNIQUE_ID_WASH_PROGRAM_DESCRIPTION.format(entry.entry_id)
    by = er.RegistryEntryDisabler.USER if disabled else None
    old = registry.async_get_or_create(
        "select",
        c.DOMAIN,
        uid,
        config_entry=entry,
        suggested_object_id="my_description",
        disabled_by=by,
    )
    registry.async_update_entity(old.entity_id, name="My description", icon="mdi:text")
    http.get(_STATUS_URL, json=_status())
    _add_stats_mocks(http)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get(old.entity_id) is None
    entity_id = registry.async_get_entity_id("sensor", c.DOMAIN, uid)
    assert entity_id == "sensor.my_description"
    sensor = registry.async_get(entity_id)
    assert sensor.name == "My description" and sensor.icon == "mdi:text"
    assert sensor.disabled_by == by
    assert (hass.states.get(entity_id) is None) is disabled
    assert not _writes(http)


async def test_never_replace_a_new_or_unrelated_registry_entry(hass, aioclient_mock):
    entry, _, _, _ = await machine(hass, aioclient_mock)
    reg = er.async_get(hass)
    uid = c.UNIQUE_ID_WASH_PROGRAM_DESCRIPTION.format(entry.entry_id)
    current = reg.async_get_entity_id("sensor", c.DOMAIN, uid)
    other = reg.async_get_or_create("select", c.DOMAIN, uid)
    _move_legacy_description(reg, entry)
    assert reg.async_get(other.entity_id) == other
    assert reg.async_get_entity_id("sensor", c.DOMAIN, uid) == current
    assert await hass.config_entries.async_unload(entry.entry_id)
    reg.async_remove(current)
    _move_legacy_description(reg, entry)
    assert reg.async_get(other.entity_id) == other
    assert reg.async_get_entity_id("sensor", c.DOMAIN, uid) is None
    assert not _writes(aioclient_mock)


async def test_disarming_while_idle_phase_is_inconsistent_preserves_lock(
    hass, aioclient_mock
):
    """Do not clear an unacknowledged start on an inconsistent disarm sample."""
    http = aioclient_mock
    entry, _, live, _ = await machine(hass, http)
    http.get(_STATUS_URL, json=_status())
    http.get(_WRITE_URL, text="")
    await _press(hass, entry)
    assert live.start_interlock.pending and len(_writes(http)) == 1
    for remote, phase in (("0", "6"), ("1", "0")):
        http.clear_requests()
        http.get(_STATUS_URL, json=_status(WiFiStatus=remote, PrPh=phase))
        await live.async_refresh()
        assert live.start_interlock.pending
        await _blocked(hass, entry, http)
        assert not _writes(http)
