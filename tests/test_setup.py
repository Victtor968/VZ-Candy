"""Fresh installs, local catalogs, entry lifecycle and identity boundaries."""

from copy import deepcopy
import json

from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.const import CONF_IP_ADDRESS, CONF_PASSWORD
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vz_candy.client.codec import _xor_encrypt
from custom_components.vz_candy.const import (
    CONF_KEY_DOWNLOADABLE_PROGRAMS,
    CONF_KEY_PROGRAMS,
    DATA_KEY_COORDINATOR,
    DOMAIN,
    UNIQUE_ID_WASH_START_BUTTON,
)
from custom_components.vz_candy.diagnostics import async_get_config_entry_diagnostics
from custom_components.vz_candy.provisioning import prepare_entry

from .common import TEST_IP
from .test_remote_button_guards import _writes
from .test_review_findings import _CBDO, _get_state
from .test_write_entities_washing_machine import _IDLE_JSON, _WD_PROGRAMS

_KEY = "test-only-123456"
_FORM = {
    CONF_IP_ADDRESS: TEST_IP,
    CONF_PASSWORD: _KEY,
    "control": False,
    "model": True,
}
_CATALOG = {
    **_CBDO,
    CONF_KEY_PROGRAMS: _WD_PROGRAMS,
    CONF_KEY_DOWNLOADABLE_PROGRAMS: [],
}
_URL = "http://" + TEST_IP


def candy_entry(hass, *, active=False, extra=None):
    entry = MockConfigEntry(
        domain="candy",
        unique_id="old",
        data={
            **deepcopy(_CATALOG),
            CONF_IP_ADDRESS: TEST_IP,
            CONF_PASSWORD: "never-import-me",
            "serial_number": "never-import-me",
            **(extra or {}),
        },
        disabled_by=None if active else ConfigEntryDisabler.USER,
    )
    entry.add_to_hass(hass)
    return entry


def stub(http):
    data = json.loads(_IDLE_JSON)
    data["statusLavatrice"].update(
        {
            "DelVal": "255",
            "DryT": "0",
            "Err": "255",
            "NtcW": "21",
            "NtcD": "19",
            "APSfreq": "5",
        }
    )
    http.get(
        _URL + "/http-read.json?encrypted=1", text=_xor_encrypt(json.dumps(data), _KEY)
    )
    http.get(
        _URL + "/http-prepareStatistics.json?encrypted=1", json={"response": "SUCCESS"}
    )
    http.get(
        _URL + "/http-getStatistics.json?encrypted=1",
        json={
            "statusCounters": {"Temp0to30": "51", "DryCotton60": "2", "DrySynt60": "3"}
        },
    )


async def configure(hass, form, entry=None):
    flow = hass.config_entries.flow
    context = (
        {"source": "user"}
        if entry is None
        else {"source": "reconfigure", "entry_id": entry.entry_id}
    )
    result = await flow.async_init(DOMAIN, context=context)
    assert result["step_id"] == context["source"]
    return await flow.async_configure(result["flow_id"], user_input=form)


@pytest.mark.parametrize("source", ["independent", "json", "monitor"])
async def test_onboard_and_reload(hass, aioclient_mock, source, caplog):
    stub(aioclient_mock)
    form = dict(_FORM, control=source != "monitor")
    old = None
    if source == "independent":
        old = candy_entry(hass, extra={CONF_KEY_PROGRAMS: []})
        before = deepcopy(dict(old.data))
    if source != "monitor":
        form["catalog"] = json.dumps(_CATALOG)
    result = await configure(hass, form)
    assert result["type"] == "create_entry", result.get("errors")
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.state is ConfigEntryState.LOADED
    assert "never-import-me" not in str(entry.data)
    registry = er.async_get(hass)
    registry_ids = {
        x.unique_id: x.entity_id
        for x in er.async_entries_for_config_entry(registry, entry.entry_id)
    }
    assert len(registry_ids) >= 15
    assert bool(hass.states.async_entity_ids("button")) == (source != "monitor")
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag == {
        "available": True,
        "confirmed": True,
        "fresh": True,
        "state": 1,
        "PrPh": 0,
        "RemTime": 0,
        "delay_minutes": 0,
        "DryT": 0,
        "statistics_prepare_rejected": False,
    }
    assert TEST_IP not in str(diag)
    assert _KEY not in str(diag) + caplog.text
    if old:
        assert old.disabled_by is ConfigEntryDisabler.USER
        assert old.data == before
    reads = len(aioclient_mock.mock_calls)
    duplicate = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert (
        duplicate["type"] == "abort"
        and duplicate["reason"] == "single_instance_allowed"
    ), duplicate
    assert len(aioclient_mock.mock_calls) == reads
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1
    wrong = dict(_FORM, ip_address="192.168.10.70")
    assert (await configure(hass, wrong, entry))["reason"] == "wrong_device"
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
    assert (
        await configure(
            hass,
            dict(_FORM, control=source == "monitor", catalog=json.dumps(_CATALOG)),
            entry,
        )
    )["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR] is not coordinator
    controls = hass.states.async_all("button")
    if source == "monitor":
        assert len(controls) == 2 and any(
            state.state != "unavailable" for state in controls
        )
        assert entry.data["mode"] == "full_control"
    else:
        # HA keeps unavailable placeholders for registered controls across reload.
        assert entry.data["mode"] == "read_only"
        assert all(state.state == "unavailable" for state in controls)
        for state in controls:
            assert state.attributes.get("restored") is True
            # HA may ignore calls targeting an unavailable placeholder.
            before_calls = len(aioclient_mock.mock_calls)
            await hass.services.async_call(
                "button", "press", {"entity_id": state.entity_id}, blocking=True
            )
            assert len(aioclient_mock.mock_calls) == before_calls
            assert hass.states.get(state.entity_id).state == "unavailable"
    for x in er.async_entries_for_config_entry(registry, entry.entry_id):
        if x.unique_id in registry_ids:
            assert registry_ids[x.unique_id] == x.entity_id
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert await async_get_config_entry_diagnostics(hass, entry) == {"available": False}
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize(
    "override",
    [
        {"model": False},
        {"control": True},
        {"control": True, "catalog": "  "},
        {"control": True, "catalog": "{}"},
        {"password": "short"},
        {"password": "é" * 16},
        {"password": "\t" * 16},
        *[
            {"ip_address": addr}
            for addr in (
                "127.0.0.1",
                "224.0.0.1",
                "169.254.169.254",
                "8.8.8.8",
                "::1",
                "10.0.0.0",
                "10.0.0.1:8080",
                "name.local",
            )
        ],
        *[
            {"catalog": json.dumps({**_CATALOG, **meta})}
            for meta in (
                {"device_model": "CBDO485TWME/1-SX"},
                {"interface_type": "3D_DUAL_AD"},
                {"brand": "Hoover"},
                {"is_washer_dryer": False},
                {CONF_KEY_PROGRAMS: [{}]},
                {CONF_KEY_PROGRAMS: [{"name": "", "position": 1}]},
            )
        ],
        {"catalog": "["},
        {"catalog": "[]"},
        {"catalog": "[" * 25000 + "]" * 25000},
        {"catalog": "x" * 1000001},
    ],
)
async def test_reject_form_before_network(hass, aioclient_mock, override):
    result = await configure(hass, _FORM | override)
    assert result["errors"] == {"base": "invalid"}
    assert not aioclient_mock.mock_calls
    assert not hass.config_entries.async_entries(DOMAIN)


@pytest.mark.parametrize(
    ("status", "text"),
    [
        (302, "redirect"),
        (503, "server"),
        (200, "bad"),
        (200, '{"response":"NO GET"}'),
        (200, '{"statusTD":{}}'),
        (200, "{}"),
    ],
)
async def test_bad_reply_does_not_create_entry(hass, aioclient_mock, status, text):
    aioclient_mock.get(_URL + "/http-read.json", status=status, text=text)
    result = await configure(hass, _FORM)
    assert result["errors"] == {"base": "cannot_connect"}
    assert len(aioclient_mock.mock_calls) == 1
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_single_owner_before_setup_and_during_writes(hass, aioclient_mock):
    stub(aioclient_mock)
    result = await configure(
        hass, dict(_FORM, control=True, catalog=json.dumps(_CATALOG))
    )
    await hass.async_block_till_done()
    entry = result["result"]
    old = candy_entry(hass, active=True)
    count = len(aioclient_mock.mock_calls)
    button = _get_state(hass, "button", UNIQUE_ID_WASH_START_BUTTON, entry.entry_id)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "button", "press", {"entity_id": button.entity_id}, blocking=True
        )
    with pytest.raises(ValueError, match="Another integration"):
        prepare_entry(hass, _FORM)
    assert len(aioclient_mock.mock_calls) == count
    assert not old.disabled_by


@pytest.mark.parametrize(
    "change",
    [
        {"device_model": "OTHER"},
        {"mode": "other"},
        {"interface_type": "3D_DUAL_AD"},
        {"simply_fi_programs": [{}]},
        {"simply_fi_programs": {}},
    ],
)
async def test_reject_invalid_persisted_metadata(hass, aioclient_mock, change):
    data = prepare_entry(hass, _FORM) | change
    entry = MockConfigEntry(domain=DOMAIN, data=data)
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert not aioclient_mock.mock_calls


def test_program_allowlist(hass):
    raw = {
        "program": {
            "name": "SPECIAL_49",
            "position": "1",
            "serial_number": "redact",
            "command_parameters": [
                {"command_parameter": {"name": "selector_position", "validation": 1}},
                {"name": "password", "validation": "redact"},
            ],
        }
    }
    origin = {
        **_CATALOG,
        CONF_KEY_PROGRAMS: [raw],
        CONF_KEY_DOWNLOADABLE_PROGRAMS: [{"name": "UNKNOWN", "password": "redact"}],
    }
    data = prepare_entry(hass, dict(_FORM, control=True, catalog=json.dumps(origin)))
    assert data[CONF_KEY_PROGRAMS] == [
        {
            "name": "SPECIAL_49",
            "position": 1,
            "command_parameters": {"selector_position": 1},
        }
    ]
    assert "redact" not in str(data)


@pytest.mark.parametrize(
    "override",
    [
        {"default_spin_speed": 1800},
        {"default_temperature": 105},
        {"available_options": -1},
        {"program_type": "OTHER"},
        {"selector_position": -1},
    ],
)
async def test_invalid_catalog_blocked_before_io(hass, aioclient_mock, override):
    catalog = {
        **_CATALOG,
        CONF_KEY_PROGRAMS: [
            {
                "name": "SPECIAL_49",
                "position": 1,
                "parameters": {"selector_position": 1, **override},
            }
        ],
    }
    result = await configure(
        hass, dict(_FORM, control=True, catalog=json.dumps(catalog))
    )
    assert result["errors"] == {"base": "invalid"}
    assert not aioclient_mock.mock_calls
    assert not hass.config_entries.async_entries(DOMAIN)
