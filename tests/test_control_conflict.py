"""Enforce one controller per endpoint independently of the catalog."""

from copy import deepcopy
import json
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_IP_ADDRESS
from homeassistant.exceptions import HomeAssistantError
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vz_candy.client import CandyClient
from custom_components.vz_candy.const import (
    CONF_KEY_PROGRAMS,
    DATA_KEY_CLIENT,
    DATA_KEY_COORDINATOR,
    DATA_KEY_WRITE_PENDING,
    DOMAIN,
    UNIQUE_ID_WASH_START_BUTTON,
    UNIQUE_ID_WASH_STOP_BUTTON,
)
from custom_components.vz_candy.provisioning import (
    ControlConflict,
    check_conflict,
    prepare_entry,
)

from .common import TEST_IP
from .test_queued_writes import _at_limiter
from .test_remote_button_guards import _writes
from .test_review_findings import _CBDO, _WRITE_URL, _get_state
from .test_setup import _CATALOG, _FORM, candy_entry, configure, stub
from .test_write_entities_washing_machine import (
    _IDLE_JSON,
    _RUNNING_JSON,
    _init_full_control_custom,
)


@pytest.mark.parametrize("control", [False, True])
async def test_active_controller_blocks_configuration_before_io(
    hass, aioclient_mock, control
):
    other = candy_entry(hass, active=True)
    before = deepcopy(dict(other.data))
    form = dict(_FORM, control=control, catalog=json.dumps(_CATALOG))
    result = await configure(hass, form)
    assert result["type"] == "form" and result["errors"] == {"base": "control_conflict"}
    assert other.data == before
    assert not hass.config_entries.async_entries(DOMAIN)
    assert not aioclient_mock.mock_calls


@pytest.mark.parametrize("control", [False, True])
async def test_stored_entry_rechecks_ownership_before_setup(
    hass, aioclient_mock, control
):
    data = prepare_entry(
        hass, dict(_FORM, control=control, catalog=json.dumps(_CATALOG))
    )
    entry = MockConfigEntry(domain=DOMAIN, data=data)
    entry.add_to_hass(hass)
    candy_entry(hass, active=True)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert entry.entry_id not in hass.data.get(DOMAIN, {})
    assert not aioclient_mock.mock_calls


async def test_disabled_but_still_loaded_is_a_conflict(hass):
    other = candy_entry(hass)
    assert other.disabled_by is not None
    # Model the short overlap between disabling another entry and unloading it.
    other.mock_state(hass, ConfigEntryState.LOADED)
    try:
        with pytest.raises(ControlConflict):
            check_conflict(hass, TEST_IP)
    finally:
        other.mock_state(hass, ConfigEntryState.NOT_LOADED)
    check_conflict(hass, TEST_IP)


async def test_disabled_controller_cannot_supply_a_missing_local_catalog(
    hass, aioclient_mock
):
    other = candy_entry(hass)
    before = deepcopy(dict(other.data))
    assert before[CONF_KEY_PROGRAMS]
    result = await configure(hass, dict(_FORM, control=True))
    assert result["type"] == "form" and result["errors"] == {"base": "invalid"}
    assert set(result["data_schema"].schema) == {
        CONF_IP_ADDRESS,
        "password",
        "model",
        "control",
        "catalog",
        "automatic",
    }
    assert other.data == before and not aioclient_mock.mock_calls
    assert not hass.config_entries.async_entries(DOMAIN)
    stub(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input=_FORM.copy()
    )
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.state is ConfigEntryState.LOADED
    assert CONF_KEY_PROGRAMS not in entry.data
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize("reconfigure", [False, True])
async def test_controller_appears_while_checking_status(
    hass, aioclient_mock, reconfigure
):
    stub(aioclient_mock)
    entry = None
    if reconfigure:
        entry = (await configure(hass, _FORM.copy()))["result"]
        await hass.async_block_till_done()
        before = deepcopy(dict(entry.data))
        coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
    calls = len(aioclient_mock.mock_calls)
    status = CandyClient.status

    async def activate_other(client):
        result = await status(client)
        candy_entry(hass, active=True)
        return result

    with patch.object(CandyClient, "status", activate_other):
        result = await configure(
            hass, dict(_FORM, control=True, catalog=json.dumps(_CATALOG)), entry
        )
    await hass.async_block_till_done()
    assert result["type"] == "form" and result["errors"] == {"base": "control_conflict"}
    assert len(aioclient_mock.mock_calls) == calls + 1 and not _writes(aioclient_mock)
    if entry:
        assert entry.data == before
        assert hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR] is coordinator
        assert entry.state is ConfigEntryState.LOADED
    else:
        assert not hass.config_entries.async_entries(DOMAIN)


@pytest.mark.parametrize(
    ("status", "target"),
    [
        (_IDLE_JSON, UNIQUE_ID_WASH_START_BUTTON),
        (_RUNNING_JSON, UNIQUE_ID_WASH_STOP_BUTTON),
    ],
    ids=["start", "stop"],
)
@pytest.mark.parametrize("situation", ["same", "different", "disabled"])
async def test_controller_changes_while_waiting_to_send(
    hass, aioclient_mock, status, target, situation
):
    entry = await _init_full_control_custom(hass, aioclient_mock, status, _CBDO)
    data = hass.data[DOMAIN][entry.entry_id]
    button = _get_state(hass, "button", target, entry.entry_id)
    assert button.state != "unavailable"
    aioclient_mock.get(_WRITE_URL, json={"response": "SUCCESS"})
    send = hass.services.async_call(
        "button", "press", {"entity_id": button.entity_id}, blocking=True
    )
    async with _at_limiter(data[DATA_KEY_CLIENT], send) as task:
        assert data[DATA_KEY_WRITE_PENDING] == 1 and not _writes(aioclient_mock)
        addr = "192.168.10.77" if situation == "different" else TEST_IP
        assert (addr != TEST_IP) == (situation == "different")
        candy_entry(hass, active=situation != "disabled", extra={CONF_IP_ADDRESS: addr})
    assert data[DATA_KEY_WRITE_PENDING] == 0
    if situation == "same":
        with pytest.raises(HomeAssistantError, match="Candy is active"):
            await task
        assert not _writes(aioclient_mock)
    else:
        await task
        (write,) = _writes(aioclient_mock)
        assert write[1].query["StSt"] == (
            "1" if target == UNIQUE_ID_WASH_START_BUTTON else "0"
        )
