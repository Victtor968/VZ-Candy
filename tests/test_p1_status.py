"""Exercise conflicting telemetry and raw replies through the real HA services."""

from dataclasses import replace
from unittest.mock import patch

from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.vz_candy import client, const as c
from custom_components.vz_candy.client.model import WashProgramState

from .test_firmware import machine
from .test_queued_writes import _at_limiter
from .test_release_guardrails import _blocked, _button, _press, _status
from .test_remote_button_guards import _writes
from .test_review_findings import _STATUS_URL, _WRITE_URL
from .test_write_entities_washing_machine import _IDLE_JSON


@pytest.mark.parametrize("mode", ["1", "7", "8"])
@pytest.mark.parametrize(
    ("phase", "error"), [("7", "11"), ("7", "0"), ("7", "255"), ("0", "11")]
)
async def test_alarm_blocks_start_until_coherent_clear(
    hass, aioclient_mock, mode, phase, error
):
    http = aioclient_mock
    entry, _, coord, _ = await machine(hass, http, MachMd=mode, PrPh=phase, Err=error)
    assert coord.status_fresh and coord.data.error == int(error)
    http.get(_WRITE_URL, text="OK")
    http.get(_STATUS_URL, text=_IDLE_JSON)
    await _blocked(hass, entry, http)
    assert not coord.start_interlock.pending
    await coord.async_refresh()
    assert coord.status_fresh and coord.data.error == 0
    await _press(hass, entry)
    (request,) = _writes(http)
    assert request[1].query["StSt"] == "1"


async def test_partial_status_and_sentinel_cannot_rearm_after_fault(
    hass, aioclient_mock
):
    http = aioclient_mock
    entry, _, coord, _ = await machine(hass, http, Err="11")
    missing = _status()
    del missing["statusLavatrice"]["Err"]
    for body in (missing, _status(Err="255"), _status(PrPh="7"), _status(Err="255")):
        http.clear_requests()
        http.get(_STATUS_URL, json=body)
        http.get(_WRITE_URL, text="OK")
        await coord.async_refresh()
        assert coord.status_fresh
        await _blocked(hass, entry, http)
        assert not _writes(http)
    http.clear_requests()
    http.get(_STATUS_URL, text=_IDLE_JSON)
    await coord.async_refresh()
    assert _button(hass, entry).state != "unavailable"


async def test_sentinel_is_not_an_alarm_by_itself(hass, aioclient_mock):
    entry, _, _, _ = await machine(hass, aioclient_mock, Err="255")
    aioclient_mock.get(_WRITE_URL, text="SUCCESS")
    aioclient_mock.get(_STATUS_URL, json=_status(MachMd="2", PrPh="2", Err="255"))
    await _press(hass, entry)
    (request,) = _writes(aioclient_mock)
    assert request[1].query["StSt"] == "1"


async def test_stop_still_works_during_fault(hass, aioclient_mock):
    entry, _, _, _ = await machine(hass, aioclient_mock, MachMd="2", PrPh="7", Err="11")
    aioclient_mock.get(_WRITE_URL, text="OK")
    aioclient_mock.get(_STATUS_URL, json=_status(Err="11"))
    await _press(hass, entry, c.UNIQUE_ID_WASH_STOP_BUTTON)
    (request,) = _writes(aioclient_mock)
    assert request[1].query["StSt"] == "0"


@pytest.mark.parametrize(
    "change", [{"error": 11}, {"program_state": WashProgramState.ERROR}]
)
async def test_fault_appears_while_start_is_queued(hass, aioclient_mock, change):
    entry, data, coord, _ = await machine(hass, aioclient_mock)
    aioclient_mock.get(_WRITE_URL, text="SUCCESS")
    aioclient_mock.get(_STATUS_URL, json=_status(Err="11"))
    async with _at_limiter(coord.client, _press(hass, entry)) as task:
        coord.async_set_updated_data(replace(coord.data, **change))
    assert isinstance(task.exception(), HomeAssistantError)
    assert not _writes(aioclient_mock)
    assert not coord.start_interlock.pending and not data[c.DATA_KEY_WRITE_PENDING]


@pytest.mark.parametrize(
    "reply", ["ERROR", " no get ", None, False, [], "unrecognised"]
)
async def test_telemetry_with_refusal_cannot_confirm_remote(
    hass, aioclient_mock, reply
):
    entry, _, coord, _ = await machine(hass, aioclient_mock, WiFiStatus="0")
    previous = coord.last_successful_read
    aioclient_mock.get(_STATUS_URL, json=_status() | {"response": reply})
    aioclient_mock.get(_WRITE_URL, text="OK")
    await coord.async_refresh()
    assert not coord.status_fresh and coord.last_successful_read == previous
    assert coord.data.remote_disabled
    await _blocked(hass, entry, aioclient_mock)


@pytest.mark.parametrize("reply", ["OK", " success "])
async def test_telemetry_with_explicit_success_is_usable(hass, aioclient_mock, reply):
    entry, _, coord, _ = await machine(hass, aioclient_mock, WiFiStatus="0")
    aioclient_mock.get(_STATUS_URL, json=_status() | {"response": reply})
    await coord.async_refresh()
    assert coord.status_fresh and not coord.data.remote_disabled
    assert _button(hass, entry).state != "unavailable"


@pytest.mark.parametrize(
    "payload",
    [
        b'{"WiFiStatus":"\xff1"}',
        b'{"statusLavatrice":{"WiFiStatus":"0","WiFi\\u0053tatus":"1"}}',
        b'{"statusLavatrice":{},"statusLavatrice":{"WiFiStatus":"1"}}',
        b'{"statusCounters":{"DryCotton60":10,"DryCotton60":0}}',
        b'{"Err":NaN}',
        b'{"Err":Infinity}',
        b'{"Err":-Infinity}',
    ],
)
def test_bad_data_cannot_be_repaired_silently(payload):
    with pytest.raises(ValueError):
        client._parse_json_safe(payload)


def test_padded_valid_reply():
    assert client._parse_json_safe(b'\x00 {"WiFiStatus":"1"} \x00') == {
        "WiFiStatus": "1"
    }


@pytest.mark.parametrize("encoded", [True, False])
@pytest.mark.parametrize(
    "bad", [b'"WiFiStatus": "0", "WiFiStatus": "1"', b'"WiFiStatus": "\xff1"']
)
async def test_bad_reply_does_not_refresh_eligibility(
    hass, aioclient_mock, encoded, bad
):
    entry, _, coord, _ = await machine(hass, aioclient_mock)
    initial = coord.last_successful_read
    damaged = _IDLE_JSON.encode().replace(b'"WiFiStatus": "1"', bad)
    assert damaged != _IDLE_JSON.encode()
    with (
        patch.object(coord.client, "use_encryption", encoded),
        patch.object(coord.client, "encryption_key", "0" * 16),
        patch.object(client, "decrypt", return_value=damaged) as decode,
        patch.object(
            client,
            "_read_limited_response",
            return_value=b"0000" if encoded else damaged,
        ),
    ):
        aioclient_mock.get(
            _STATUS_URL.replace("encrypted=0", f"encrypted={int(encoded)}"),
            text="fixture",
        )
        await coord.async_refresh()
        assert decode.call_count == int(encoded)
    assert not coord.status_fresh and coord.last_successful_read == initial
    await _blocked(hass, entry, aioclient_mock)


@pytest.mark.parametrize(
    "reply", [b'{"response":"ERROR","response":"SUCCESS"}', b"SUCC\xffESS"]
)
async def test_bad_acknowledgement_keeps_interlock(hass, aioclient_mock, reply):
    entry, _, coord, _ = await machine(hass, aioclient_mock)
    aioclient_mock.get(_WRITE_URL, text="fixture")
    aioclient_mock.get(_STATUS_URL, text=_IDLE_JSON)
    with (
        patch.object(
            client, "_read_limited_response", side_effect=[reply, _IDLE_JSON.encode()]
        ),
        pytest.raises(HomeAssistantError, match="not confirmed"),
    ):
        await _press(hass, entry)
    assert coord.status_fresh and coord.start_interlock.pending
    await _blocked(hass, entry, aioclient_mock)
    assert len(_writes(aioclient_mock)) == 1
