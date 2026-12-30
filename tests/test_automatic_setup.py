"""Exercise automatic onboarding using local ciphertext and mocked cloud responses."""

import hashlib
import json
from unittest.mock import patch

import aiohttp
from homeassistant.config_entries import ConfigEntryState
import pytest

from custom_components.vz_candy import config_flow, const as c
from custom_components.vz_candy.client import cloud_setup
from custom_components.vz_candy.client.codec import _xor_encrypt
from custom_components.vz_candy.client.key_recovery import (
    find_washer_key,
    recover_washer_key,
)
from custom_components.vz_candy.const import (
    CONF_KEY_DOWNLOADABLE_PROGRAMS,
    CONF_KEY_PROGRAMS,
    DOMAIN,
)
from custom_components.vz_candy.model_profiles import CBDO485TWME_PROFILE as PROFILE

from .test_catalog_integrity import _choose
from .test_remote_button_guards import _writes
from .test_review_findings import _WRITE_URL, _get_state
from .test_setup import _CATALOG, _FORM, _KEY, _URL, candy_entry, configure, stub
from .test_write_entities_washing_machine import _IDLE_JSON

_AUTO = dict(_FORM, password="", automatic=True)
_EMAIL = "example-cbdo@example.invalid"
_PASS = "mock-account-password"
_CREDENTIALS = {"email": _EMAIL, "password": _PASS}
_CLOUD_KEY = "simulated-id-token"
_COG = "simulated-cognito-token"


@pytest.fixture(autouse=True)
def offline_cloud_session(hass, aioclient_mock):
    """Use a separate mock-backed session with the same request/close API."""
    with patch.object(
        cloud_setup,
        "ClientSession",
        side_effect=lambda **kwargs: aioclient_mock.create_session(hass.loop),
    ) as factory:
        yield factory


def appliance(**changes):
    return {
        "appliance": {
            "appliance_model": PROFILE.model,
            "interface_type": PROFILE.interface_type,
            "appliance_type": "washer_dryer",
            "brand": "candy",
            "encryption_key": _KEY,
            "current_status_parameters": {"ip_address": "192.168.10.99"},
            "sixteen_digits_code": "never-store-serial",
            "programs": _CATALOG[CONF_KEY_PROGRAMS],
            **changes,
        }
    }


def cloud_replies(http, *, appliances=None, recipes=None):
    """Register the vendor URLs independently of dynamic PKCE queries."""
    http.get(cloud_setup._CIAM + "/authorize", json={"session_id": "setup-session"})
    http.post(
        cloud_setup._CIAM + "/token",
        json={"tokens": {"id_token": _CLOUD_KEY, "cognito_token": _COG}},
    )
    http.get(
        cloud_setup._API + "/appliances.json",
        json=[appliance()] if appliances is None else appliances,
    )
    http.get(
        cloud_setup._API + "/wm_wd_programs.json",
        json={"wm_wd_programs": []} if recipes is None else recipes,
    )


def cloud_calls(http):
    return [call for call in http.mock_calls if call[1].scheme == "https"]


@pytest.mark.parametrize("indent", [None, 1, 2, 4, "\t"])
@pytest.mark.parametrize("prefix", ["", "\r\n", " "])
def test_recover_exact_key_across_json_layouts(indent, prefix):
    text = prefix + json.dumps(json.loads(_IDLE_JSON), indent=indent)
    assert find_washer_key(bytes.fromhex(_xor_encrypt(text, _KEY))) == _KEY


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"abc",
        b"\x00" * 100,
        b'{"statusLavatrice":{}}',
        bytes.fromhex(_xor_encrypt('{"statusTD":{}}', _KEY)),
        bytes.fromhex(_xor_encrypt('{"statusLavatrice":{},"response":"ERROR"}', _KEY)),
        bytes.fromhex(_xor_encrypt('{"statusLavatrice":1}', _KEY)),
        bytes.fromhex(
            _xor_encrypt('{"statusLavatrice":{},"statusLavatrice":{}}', _KEY)
        ),
    ],
)
def test_recovery_rejects_non_status(payload):
    with pytest.raises(ValueError, match="unique washer key"):
        find_washer_key(payload)


@pytest.mark.parametrize("with_catalog", [False, True])
async def test_auto_local_only(hass, aioclient_mock, with_catalog):
    stub(aioclient_mock)
    form = dict(_AUTO, control=with_catalog)
    if with_catalog:
        form["catalog"] = json.dumps(_CATALOG)
    result = await configure(hass, form)
    assert result["type"] == "create_entry", result.get("errors")
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data["password"] == _KEY
    assert (CONF_KEY_PROGRAMS in entry.data) == with_catalog
    assert not cloud_calls(aioclient_mock)
    assert not _writes(aioclient_mock)


async def test_auto_cloud_setup_and_offline_reload(hass, aioclient_mock, caplog):
    stub(aioclient_mock)
    cloud_replies(aioclient_mock)
    result = await configure(hass, dict(_AUTO, control=True))
    assert result["step_id"] == "cloud", result
    assert not cloud_calls(aioclient_mock)
    assert not hass.config_entries.async_entries(DOMAIN)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input=_CREDENTIALS
    )
    assert result["type"] == "create_entry", result.get("errors")
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data["password"] == _KEY
    assert entry.data[CONF_KEY_PROGRAMS]
    assert entry.data[CONF_KEY_DOWNLOADABLE_PROGRAMS] == []
    calls = cloud_calls(aioclient_mock)
    assert [call[1].path for call in calls] == [
        "/ciam/authorize",
        "/ciam/token",
        "/api/v1/appliances.json",
        "/api/v1/wm_wd_programs.json",
    ]
    assert calls[0][1].query["username"] == _EMAIL
    assert calls[0][1].query["password"] == _PASS
    assert calls[2][1].query["with_hidden_programs"] == "1"
    assert calls[3][1].query["interface_type"] == "Bianca"
    for private in (
        _EMAIL,
        _PASS,
        _CLOUD_KEY,
        _COG,
        "never-store-serial",
        "setup-session",
    ):
        assert private not in str(entry.data) + caplog.text
    assert await hass.config_entries.async_unload(entry.entry_id)
    # Any later cloud attempt must fail. Reload and polling still use the LAN.
    with patch.object(
        cloud_setup, "fetch_catalog", side_effect=AssertionError("Cloud in runtime")
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert len(cloud_calls(aioclient_mock)) == 4
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"model": False}, "invalid"),
        ({"ip_address": "8.8.8.8"}, "invalid"),
        ({"password": "wrong-key-000000"}, "key_recovery_failed"),
    ],
)
async def test_invalid_automatic_settings(hass, aioclient_mock, changes, error):
    stub(aioclient_mock)
    result = await configure(hass, dict(_AUTO, **changes))
    assert result["errors"] == {"base": error}
    if error == "invalid":
        assert not aioclient_mock.mock_calls
    assert not cloud_calls(aioclient_mock)
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (302, "redirect"),
        (503, "error"),
        (200, "not hex"),
        (200, '{"response":"NO GET"}'),
    ],
)
async def test_key_recovery_bad_reply(hass, aioclient_mock, status, body):
    aioclient_mock.get(_URL + "/http-read.json?encrypted=1", status=status, text=body)
    result = await configure(hass, _AUTO)
    assert result["errors"] == {"base": "key_recovery_failed"}
    assert len(aioclient_mock.mock_calls) == 1
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_automatic_control_conflict_before_key_read(hass, aioclient_mock):
    candy_entry(hass, active=True)
    result = await configure(hass, _AUTO)
    assert result["errors"] == {"base": "control_conflict"}
    assert not aioclient_mock.mock_calls


@pytest.mark.parametrize(
    "appliances",
    [
        [],
        [appliance(encryption_key="different-key000")],
        [appliance(), appliance()],
        [appliance(appliance_model="another-model")],
        [appliance(interface_type="3D_DUAL_AD")],
        [appliance(brand="Hoover")],
        [appliance(appliance_type="washer")],
        [appliance(programs=[])],
        [None],
        {},
    ],
)
async def test_cloud_refuses_unmatched_or_wrong_appliance(
    hass, aioclient_mock, appliances
):
    stub(aioclient_mock)
    cloud_replies(aioclient_mock, appliances=appliances)
    result = await configure(hass, dict(_AUTO, control=True))
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input=_CREDENTIALS
    )
    assert result["step_id"] == "cloud"
    assert result["errors"] == {"base": "cloud_failed"}
    assert len(cloud_calls(aioclient_mock)) == 3
    assert not hass.config_entries.async_entries(DOMAIN)
    assert not _writes(aioclient_mock)


async def test_cloud_catalog_validated_before_entry(hass, aioclient_mock):
    stub(aioclient_mock)
    cloud_replies(
        aioclient_mock,
        appliances=[appliance(programs=[{"name": "bad", "position": 1}])],
    )
    result = await configure(hass, dict(_AUTO, control=True))
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input=_CREDENTIALS
    )
    assert result["step_id"] == "cloud"
    assert result["errors"] == {"base": "invalid"}
    assert not hass.config_entries.async_entries(DOMAIN)
    assert not _writes(aioclient_mock)


async def test_cloud_credentials_required_and_redirect_refused(
    hass, aioclient_mock, caplog
):
    stub(aioclient_mock)
    aioclient_mock.get(
        cloud_setup._CIAM + "/authorize",
        status=302,
        headers={"Location": "https://example.invalid/"},
    )
    result = await configure(hass, dict(_AUTO, control=True))
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={"email": "", "password": ""}
    )
    assert result["errors"] == {"base": "cloud_failed"}
    assert not cloud_calls(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input=_CREDENTIALS
    )
    assert result["errors"] == {"base": "cloud_failed"}
    assert len(cloud_calls(aioclient_mock)) == 1
    assert _PASS not in caplog.text
    assert not hass.config_entries.async_entries(DOMAIN)


@pytest.mark.parametrize(
    ("stage", "reply"),
    [
        ("authorize", {}),
        ("authorize", []),
        ("authorize", {"session_id": 5}),
        ("authorize", {"session_id": " "}),
        ("token", {}),
        ("token", {"tokens": {"id_token": _CLOUD_KEY}}),
        ("token", {"tokens": {"id_token": _CLOUD_KEY, "cognito_token": 0}}),
        ("recipes", {"wrong": []}),
        ("recipes", [None]),
        ("recipes", [{"wm_wd_program": 7}]),
    ],
)
async def test_malformed_cloud_responses(hass, aioclient_mock, stage, reply):
    authorize = reply if stage == "authorize" else {"session_id": "setup-session"}
    token = (
        reply
        if stage == "token"
        else {"tokens": {"id_token": _CLOUD_KEY, "cognito_token": _COG}}
    )
    recipes = reply if stage == "recipes" else []
    aioclient_mock.get(cloud_setup._CIAM + "/authorize", json=authorize)
    aioclient_mock.post(cloud_setup._CIAM + "/token", json=token)
    aioclient_mock.get(cloud_setup._API + "/appliances.json", json=[appliance()])
    aioclient_mock.get(cloud_setup._API + "/wm_wd_programs.json", json=recipes)
    with pytest.raises(cloud_setup.CloudSetupError, match="Could not retrieve"):
        await cloud_setup.fetch_catalog(_EMAIL, _PASS, _KEY)
    assert (
        len(cloud_calls(aioclient_mock))
        == {"authorize": 1, "token": 2, "recipes": 4}[stage]
    )


@pytest.mark.parametrize(
    "reply",
    [
        b"invalid json",
        b'{"session_id":"first","session_id":"second"}',
        b"\xff",
        b"a" * 1025,
    ],
)
async def test_cloud_refuses_bad_or_overlong_body(
    hass, aioclient_mock, monkeypatch, reply
):
    monkeypatch.setattr(cloud_setup, "_MAX_BYTES", 1024)
    aioclient_mock.get(cloud_setup._CIAM + "/authorize", content=reply)
    with pytest.raises(cloud_setup.CloudSetupError, match="Could not retrieve"):
        await cloud_setup.fetch_catalog(_EMAIL, _PASS, _KEY)
    assert len(cloud_calls(aioclient_mock)) == 1


@pytest.mark.parametrize("error", [TimeoutError, aiohttp.ClientConnectionError])
async def test_cloud_transport_failure_sanitized(hass, aioclient_mock, error):
    aioclient_mock.get(cloud_setup._CIAM + "/authorize", exc=error(_PASS))
    with pytest.raises(cloud_setup.CloudSetupError, match="Could not retrieve") as exc:
        await cloud_setup.fetch_catalog(_EMAIL, _PASS, _KEY)
    assert _PASS not in str(exc.value)
    assert exc.value.__suppress_context__


async def test_cloud_pkce_and_wrapped_recipe_fields(
    hass, aioclient_mock, offline_cloud_session
):
    recipe = {"name": "EXAMPLE_RECIPE", "position": 56, "parent": 1}
    cloud_replies(aioclient_mock, recipes=[{"wm_wd_program": recipe}])
    catalog = await cloud_setup.fetch_catalog(_EMAIL, _PASS, _KEY)
    authorize, token, appliances, recipes = cloud_calls(aioclient_mock)
    verifier = token[2]["code_verifier"]
    assert authorize[1].query["code_challenge"] == cloud_setup._base64url(
        hashlib.sha256(verifier.encode()).digest()
    )
    assert token[2]["session_id"] == "setup-session"
    for request in (appliances, recipes):
        assert request[3]["Authorization"] == f"Bearer {_CLOUD_KEY}"
        assert request[3]["cognito-token"] == _COG
    assert catalog[CONF_KEY_DOWNLOADABLE_PROGRAMS] == [recipe]
    assert offline_cloud_session.call_args.kwargs == {"trust_env": False}
    assert set(catalog) == {
        "device_model",
        "interface_type",
        CONF_KEY_PROGRAMS,
        CONF_KEY_DOWNLOADABLE_PROGRAMS,
    }


async def test_auto_reconfigure_cloud_upgrade_and_same_address(hass, aioclient_mock):
    stub(aioclient_mock)
    initial = await configure(hass, _AUTO)
    entry = initial["result"]
    await hass.async_block_till_done()
    initial_reads = aioclient_mock.call_count
    wrong = await configure(hass, dict(_AUTO, ip_address="192.168.10.70"), entry)
    assert wrong["reason"] == "wrong_device"
    assert aioclient_mock.call_count == initial_reads
    cloud_replies(aioclient_mock)
    result = await configure(hass, dict(_AUTO, control=True), entry)
    assert result["step_id"] == "cloud"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input=_CREDENTIALS
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data["mode"] == "full_control"
    assert entry.data[CONF_KEY_PROGRAMS]
    assert not _writes(aioclient_mock)


async def test_cloud_rechecks_controller_before_account_request(hass, aioclient_mock):
    stub(aioclient_mock)
    result = await configure(hass, dict(_AUTO, control=True))
    candy_entry(hass, active=True)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input=_CREDENTIALS
    )
    assert result["errors"] == {"base": "control_conflict"}
    assert not cloud_calls(aioclient_mock)
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_cloud_step_without_local_proof_cannot_authenticate(hass, aioclient_mock):
    flow = config_flow.ConfigFlow()
    flow.hass = hass
    result = await flow.async_step_cloud(_CREDENTIALS)
    assert result["reason"] == "cloud_not_ready"
    assert not aioclient_mock.mock_calls


async def test_cloud_catalog_controls_work_with_cloud_disconnected(
    hass, aioclient_mock
):
    recipe = {
        "name": "DUAL_WM_WD_PROGRAM_NAME_SPECIAL_49",
        "position": 1,
        "command_parameters": {
            "selector_position": 1,
            "selector_position_dry": 7,
            "program_type": "W",
            "pr_code": 136,
            "default_temperature": 40,
            "maximum_temperature": 40,
            "default_spin_speed": 800,
            "maximum_spin_speed": 1400,
            "dry": 255,
        },
    }
    stub(aioclient_mock)
    cloud_replies(aioclient_mock, appliances=[appliance(programs=[recipe])])
    flow = await configure(hass, dict(_AUTO, control=True))
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], user_input=_CREDENTIALS
    )
    assert result["type"] == "create_entry"
    entry = result["result"]
    await hass.async_block_till_done()
    # Remove *all* cloud mocks before reload. Only the LAN status/statistics
    # endpoints are supplied from this point on.
    aioclient_mock.clear_requests()
    stub(aioclient_mock)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await _choose(hass, entry, c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, "wash_and_dry")
    await _choose(hass, entry, c.UNIQUE_ID_WASH_DRY_SELECT, "iron_dry")
    await _choose(hass, entry, c.UNIQUE_ID_WASH_TEMP_SELECT, "30")
    await _choose(hass, entry, c.UNIQUE_ID_WASH_SPIN_SELECT, "1200")
    await _choose(hass, entry, c.UNIQUE_ID_WASH_DELAY_NUMBER, 120)
    assert not _writes(aioclient_mock)
    aioclient_mock.clear_requests()
    scheduled = json.loads(_IDLE_JSON)
    scheduled["statusLavatrice"].update(
        MachMd="5", DelVal="2", DryT="3", RemTime="129", Temp="30", SpinSp="12"
    )
    aioclient_mock.get(_WRITE_URL, text=_xor_encrypt('{"response":"SUCCESS"}', _KEY))
    aioclient_mock.get(
        _URL + "/http-read.json?encrypted=1",
        text=_xor_encrypt(json.dumps(scheduled), _KEY),
    )
    start = _get_state(hass, "button", c.UNIQUE_ID_WASH_START_BUTTON, entry.entry_id)
    await hass.services.async_call(
        "button", "press", {"entity_id": start.entity_id}, blocking=True
    )
    (write,) = _writes(aioclient_mock)
    query = "Write=1&Pa=0&Sel=0&PrNm=1&DelMd=1&DelVl=2&TmpTgt=30&TmpDf=40&SpdTgt=12&SpdDef=8&Stm=0&Dry=3&RecipeId=0&CheckUpState=0"
    assert dict(write[1].query) == {"encrypted": "1", "data": _xor_encrypt(query, _KEY)}
    coordinator = hass.data[c.DOMAIN][entry.entry_id][c.DATA_KEY_COORDINATOR]
    await coordinator.async_refresh()
    assert (
        _get_state(hass, "sensor", c.UNIQUE_ID_WASH_DELAY, entry.entry_id).state
        == "120"
    )
    aioclient_mock.clear_requests()
    stub(aioclient_mock)
    aioclient_mock.get(_WRITE_URL, text=_xor_encrypt('{"response":"SUCCESS"}', _KEY))
    stop = _get_state(hass, "button", c.UNIQUE_ID_WASH_STOP_BUTTON, entry.entry_id)
    await hass.services.async_call(
        "button", "press", {"entity_id": stop.entity_id}, blocking=True
    )
    (cancel,) = _writes(aioclient_mock)
    assert cancel[1].query["data"] == _xor_encrypt(
        "Write=1&StSt=0&DelMd=0&PrNm=1", _KEY
    )
    assert not cloud_calls(aioclient_mock)


@pytest.mark.parametrize("conflict", [False, True])
async def test_auto_rechecks_status_and_conflict_before_cloud(
    hass, aioclient_mock, conflict
):
    stub(aioclient_mock)

    async def recover_then_change(session, address):
        key = await recover_washer_key(session, address)
        if conflict:
            candy_entry(hass, active=True)
        else:
            aioclient_mock.clear_requests()
            aioclient_mock.get(_URL + "/http-read.json?encrypted=1", status=503)
        return key

    with patch.object(
        config_flow, "recover_washer_key", side_effect=recover_then_change
    ):
        result = await configure(hass, dict(_AUTO, control=True))
    assert result["errors"] == {
        "base": "control_conflict" if conflict else "cannot_connect"
    }
    assert not cloud_calls(aioclient_mock)
    assert not hass.config_entries.async_entries(DOMAIN)
