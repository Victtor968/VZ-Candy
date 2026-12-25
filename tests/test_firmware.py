"""HTTP and Home Assistant state transitions on the isolated 3D_DUAL simulator."""

import asyncio
import json
import logging
from unittest.mock import AsyncMock, patch

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest

import custom_components.vz_candy as vz
from custom_components.vz_candy import client as api, const as c
from custom_components.vz_candy.client.codec import _xor_encrypt
from custom_components.vz_candy.client.model import MachineState, WasherDryerDryTarget
from custom_components.vz_candy.client.washer_start_diagnostics import (
    WasherStartDiagnostics,
)
from custom_components.vz_candy.number import WashDelayNumber
from custom_components.vz_candy.schedule import remember_start
from custom_components.vz_candy.statistics import last_counter_state

from .common import TEST_IP
from .test_remote_button_guards import _writes
from .test_review_findings import (
    _CBDO,
    _PREPARE_URL,
    _STATISTICS_URL,
    _STATUS_URL,
    _WRITE_URL,
    _get_state,
)
from .test_setup import _KEY
from .test_write_entities_washing_machine import _IDLE_JSON, _init_full_control_custom


async def machine(hass, http, **changes):
    obj = json.loads(_IDLE_JSON)
    obj["statusLavatrice"].update(changes)
    entry = await _init_full_control_custom(hass, http, json.dumps(obj), _CBDO)
    data = hass.data[c.DOMAIN][entry.entry_id]
    http.clear_requests()
    return entry, data, data[c.DATA_KEY_COORDINATOR], data[c.DATA_KEY_STATS_COORDINATOR]


@pytest.mark.parametrize(
    "reason",
    [
        "ERROR",
        "no get",
        "503",
        "corrupt",
        "zero",
        "drop",
        "busy",
        "no_counters",
        "failed",
        "malformed",
        "negative",
    ],
)
async def test_bad_statistics_never_overwrite_real_totals(hass, aioclient_mock, reason):
    entry, data, coord, stats = await machine(hass, aioclient_mock)
    http = aioclient_mock
    http.get(_PREPARE_URL, json={"response": "SUCCESS"})
    http.get(
        _STATISTICS_URL,
        json={
            "statusCounters": {"Temp0to30": 1200, "DrySynt60": "8", "DryCotton60": "4"}
        },
    )
    await stats.async_request_refresh()
    assert stats.data.total_cycles == 1200 and stats.data.total_drying_cycles == 12
    http.clear_requests()
    if reason == "busy":
        data[c.DATA_KEY_WRITE_PENDING] = 1
    else:
        reply = reason if reason in ("ERROR", "no get") else "SUCCESS"
        http.get(
            _PREPARE_URL,
            status=503 if reason == "503" else 200,
            json={"response": reply},
        )
        body = {"statusCounters": {"Temp40": "0", "DryCotton60": "13"}}
        if reason == "failed":
            body = {"response": "NO GET"}
        elif reason == "corrupt":
            body = {"statusCounters": None}
        elif reason == "malformed":
            body = {"other": 1}
        elif reason == "no_counters":
            body = {"statusCounters": {}}
        elif reason == "negative":
            body = {"statusCounters": {"Temp40": -3}}
        elif reason == "drop":
            body = {"statusCounters": {"Temp40": 1201, "DrySynt60": "11"}}
        http.get(_STATISTICS_URL, json=body)
    await stats.async_refresh()
    await hass.async_block_till_done()
    for template, total in [
        (c.UNIQUE_ID_WASH_TOTAL_CYCLES, 1200),
        (c.UNIQUE_ID_WASH_DRY_TOTAL_CYCLES, 12),
    ]:
        obj = _get_state(hass, "sensor", template, entry.entry_id)
        assert obj.state == str(total)
        assert last_counter_state(hass, obj.entity_id) == obj
        if reason in {"ERROR", "no get"}:
            assert obj.attributes["statistics_status"] == "firmware_rejected_cached"
        elif reason != "busy":
            assert obj.attributes["statistics_status"] == "cached"
    if reason == "busy":
        assert not http.mock_calls
        data[c.DATA_KEY_WRITE_PENDING] = 0
    if reason in {"ERROR", "no get", "503"}:
        assert [x[1].path for x in http.mock_calls] == ["/http-prepareStatistics.json"]
    assert not _writes(http)
    http.clear_requests()
    http.get(_PREPARE_URL, json={"response": "OK"})
    http.get(
        _STATISTICS_URL,
        json={"statusCounters": {"Temp40": 1201, "DrySynt60": "9", "DryCotton60": "4"}},
    )
    with patch.object(api, "STATISTICS_PREPARATION_DELAY", 0.001):
        await stats.async_request_refresh()
    assert stats.data.total_cycles == 1201 and stats.data.total_drying_cycles == 13
    assert not stats.statistics_stale and not stats.statistics_prepare_rejected
    assert not coord.statistics_pending and not data[c.DATA_KEY_WRITE_PENDING]


async def test_no_statistics_at_start(hass, aioclient_mock):
    http = aioclient_mock
    http.get(_PREPARE_URL, json={"response": "ERROR"})
    entry, data, _, stats = await machine(hass, http)
    assert stats.data is None
    state = _get_state(hass, "sensor", c.UNIQUE_ID_WASH_TOTAL_CYCLES, entry.entry_id)
    assert state.state == "unknown"
    assert state.attributes["statistics_status"] == "firmware_rejected"
    data[c.DATA_KEY_WRITE_PENDING] = 1
    await stats.async_refresh()
    assert not stats.last_update_success and not http.mock_calls
    data[c.DATA_KEY_WRITE_PENDING] = 0
    http.get(_PREPARE_URL, status=502)
    await stats.async_refresh()
    assert not stats.last_update_success and stats.data is None


@pytest.mark.parametrize("mode", ["1", "2", "5"])
async def test_timeout_semantics(hass, aioclient_mock, mode):
    entry, _, coord, _ = await machine(
        hass, aioclient_mock, MachMd=mode, DelVal="2" if mode == "5" else "0"
    )
    previous = coord.last_successful_read
    with patch.object(coord.client, "status", side_effect=TimeoutError):
        for _ in range(4):
            await coord.async_refresh()
            assert not coord.status_fresh and coord.last_successful_read == previous
    if mode == "1":
        assert coord.data.machine_state == MachineState.OFF
        assert not coord.data.remote_control
    else:
        assert not coord.last_update_success
        assert coord.data.machine_state != MachineState.OFF
    aioclient_mock.get(_STATUS_URL, text=_IDLE_JSON)
    await coord.async_refresh()
    assert coord.status_fresh
    assert coord.data.machine_state == MachineState.IDLE
    assert not _writes(aioclient_mock)
    remember_start(hass, entry.entry_id, None)


async def test_alarm_lifecycle_distinguishes_missing_unknown_and_clear(
    hass, aioclient_mock
):
    with (
        patch.object(vz, "pn_async_create") as create,
        patch.object(vz, "pn_async_dismiss") as dismiss,
    ):
        entry, _, coord, _ = await machine(hass, aioclient_mock, Err="11")
        assert create.call_count == 1 and "E11" in create.call_args.kwargs["title"]
        for code in (None, 11, 245, 12, 12, 0):
            obj = json.loads(_IDLE_JSON)
            if code is None:
                obj["statusLavatrice"].pop("Err")
            else:
                obj["statusLavatrice"]["Err"] = str(code)
            with patch.object(coord.client, "fetch_raw_status", return_value=obj):
                await coord.async_refresh()
            if code != 0:
                dismiss.assert_not_called()
        assert create.call_count == 2 and "E12" in create.call_args.kwargs["title"]
        dismiss.assert_called_once()
        assert c.NOTIF_ID_WASH_ERROR.format(entry.entry_id) in str(dismiss.call_args)


@pytest.mark.parametrize(
    "value", [-1, 0.5, 30, 119, 120.1, 1440, float("inf"), float("nan")]
)
async def test_invalid_delay_not_rounded_into_immediate_start(
    hass, aioclient_mock, value
):
    entry, data, coord, _ = await machine(hass, aioclient_mock)
    entity = WashDelayNumber(coord, entry, data[c.DATA_KEY_CLIENT])
    with pytest.raises(ServiceValidationError):
        await entity.async_set_native_value(value)
    assert entity.native_value == 0
    assert not aioclient_mock.mock_calls


@pytest.mark.parametrize(
    "value", ["unknown", "unavailable", "30", "120.5", "1440", "-5", "nan"]
)
async def test_invalid_number_state_prevents_start(hass, aioclient_mock, value):
    entry, _, _, _ = await machine(hass, aioclient_mock)
    num = _get_state(hass, "number", c.UNIQUE_ID_WASH_DELAY_NUMBER, entry.entry_id)
    btn = _get_state(hass, "button", c.UNIQUE_ID_WASH_START_BUTTON, entry.entry_id)
    hass.states.async_set(num.entity_id, value)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "button", "press", {"entity_id": btn.entity_id}, blocking=True
        )
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize(
    "status",
    ["junk", "[]", '{"response":"UNKNOWN"}', '{"response":false}', "ERROR", "no get"],
)
async def test_unrecognized_ack_is_not_success(hass, aioclient_mock, status):
    entry, data, _, _ = await machine(hass, aioclient_mock)
    aioclient_mock.get(_WRITE_URL, text=status)
    btn = _get_state(hass, "button", c.UNIQUE_ID_WASH_START_BUTTON, entry.entry_id)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "button", "press", {"entity_id": btn.entity_id}, blocking=True
        )
    assert len(_writes(aioclient_mock)) == 1 and not data[c.DATA_KEY_WRITE_PENDING]


@pytest.mark.parametrize(
    "error", [TimeoutError(), api.CandyCommandHTTPError(502), asyncio.CancelledError()]
)
async def test_diag_cannot_leak_or_duplicate(error, caplog):
    caplog.set_level(logging.DEBUG, logger="custom_components.vz_candy.washer_start")
    send = AsyncMock()
    diag = WasherStartDiagnostics()
    await diag.send("PrNm=1&Dry=3", send, lambda: 0)
    send.side_effect = error
    with pytest.raises(type(error)):
        await diag.send("PrNm=1&Private=CANARY", send, lambda: 60)
    assert send.await_count == 2
    assert "CANARY" not in caplog.text
    assert "first_DryT=not_observed" in caplog.text
    assert (diag.pending is None) == isinstance(error, asyncio.CancelledError)


async def test_encrypted_single_request(hass, aioclient_mock):
    client = api.CandyClient(
        async_get_clientsession(hass),
        TEST_IP,
        _KEY,
        True,
        "3D_DUAL",
        write_enabled=True,
    )
    aioclient_mock.get(_WRITE_URL, text=_xor_encrypt('{"response":"SUCCESS"}', _KEY))
    command = "Write=1&PrNm=1&Dry=3&DelMd=1&DelVl=2"
    await client.send_washer_start(command)
    (request,) = _writes(aioclient_mock)
    assert dict(request[1].query) == {
        "encrypted": "1",
        "data": _xor_encrypt(command, _KEY),
    }
    assert "Dry=" not in str(request[1])
    with pytest.raises(ValueError):
        api.CandyClient(async_get_clientsession(hass), TEST_IP, "", True, "OTHER")


@pytest.mark.parametrize("bad", ["abc", "255", "-1", None])
def test_bad_target_is_not_a_valid_program(bad):
    assert WasherDryerDryTarget.from_raw(bad) is None


@pytest.mark.parametrize(
    ("code", "label"),
    [
        (1, "extra_dry"),
        (2, "cupboard_dry"),
        (3, "iron_dry"),
        (4, "cooldown"),
        (5, "120_minutes"),
        (6, "90_minutes"),
        (7, "60_minutes"),
        (8, "30_minutes"),
    ],
)
def test_dry_read_mapping(code, label):
    assert WasherDryerDryTarget.from_raw(str(code)).label == label
