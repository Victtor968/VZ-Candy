from datetime import timedelta
import json
import logging
from unittest.mock import patch

from homeassistant.const import CONF_IP_ADDRESS, CONF_PASSWORD
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vz_candy.client import (
    CandyCommandRejected,
    parse_wash_programs,
    resolve_downloadable_programs,
)
from custom_components.vz_candy.client.model import (
    DownloadableProgram,
    WashingMachineStatus,
)
from custom_components.vz_candy.const import (
    CONF_KEY_DEVICE_MODEL,
    CONF_KEY_INTERFACE_TYPE,
    CONF_KEY_IS_DISHWASHER,
    CONF_KEY_IS_TUMBLE_DRYER,
    CONF_KEY_IS_WASHER_DRYER,
    CONF_KEY_MODE,
    CONF_KEY_PROGRAMS,
    CONF_KEY_USE_ENCRYPTION,
    DATA_KEY_CLIENT,
    DATA_KEY_COORDINATOR,
    DOMAIN,
    MODE_FULL_CONTROL,
    MODE_READ_ONLY,
    UNIQUE_ID_WASH_DRY_TARGET,
    UNIQUE_ID_WASH_NFC_SWITCH,
    UNIQUE_ID_WASH_PROGRAM_SELECT,
    UNIQUE_ID_WASH_SPIN_SELECT,
    UNIQUE_ID_WASH_TEMP_SELECT,
)
from custom_components.vz_candy.model_profiles import (
    uses_cbdo_profile,
    washer_model_profile,
)

from .test_write_entities_washing_machine import (
    _IDLE_JSON,
    _NFC_PROGRAMS,
    _PROGRAMS,
    _state,
)

_MODEL = "CBDO485TWME/1-S"

_METADATA = {
    CONF_KEY_INTERFACE_TYPE: "3D_DUAL",
    CONF_KEY_DEVICE_MODEL: _MODEL,
    CONF_KEY_IS_WASHER_DRYER: True,
}

_LOCAL = {
    **_METADATA,
    CONF_KEY_MODE: MODE_READ_ONLY,
    CONF_KEY_IS_WASHER_DRYER: True,
}


def _status(**options):
    payload = json.loads(_IDLE_JSON)
    payload["statusLavatrice"].update(options)
    return payload


async def _load(hass, http, index, config, **options):
    address = f"192.168.22.{index}"
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=f"fixture-{index}",
        data={
            CONF_IP_ADDRESS: address,
            CONF_KEY_USE_ENCRYPTION: False,
            CONF_PASSWORD: "",
            CONF_KEY_MODE: MODE_FULL_CONTROL,
            CONF_KEY_PROGRAMS: _PROGRAMS,
            **config,
        },
    )
    url = f"http://{address}"
    http.get(url + "/http-read.json?encrypted=0", json=_status(**options))
    http.get(
        url + "/http-prepareStatistics.json?encrypted=0", json={"response": "SUCCESS"}
    )
    http.get(
        url + "/http-getStatistics.json?encrypted=0",
        json={"statusCounters": {"Temp0to30": "51"}},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry, hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]


@pytest.mark.parametrize("data", [_METADATA, _LOCAL])
async def test_profile_idle_sentinel_and_error(hass, aioclient_mock, data):
    entry, coord = await _load(hass, aioclient_mock, 3, data, DelVal="255", Err="255")
    assert coord.data.delay_value == 0
    assert coord.data.error == 255
    assert coord.wash_scheduled_start is None
    if data == _LOCAL:
        assert not washer_model_profile(
            entry.data, allow_local=False
        ).combined_dry_targets
        assert not hass.states.async_entity_ids("button") or all(
            "start" not in name for name in hass.states.async_entity_ids("button")
        )
    assert not [c for c in aioclient_mock.mock_calls if c[1].path == "/http-write.json"]


@pytest.mark.parametrize("marker", [CONF_KEY_IS_DISHWASHER, CONF_KEY_IS_TUMBLE_DRYER])
@pytest.mark.parametrize("metadata", [_METADATA, _LOCAL])
def test_conflicting_appliance_metadata_is_not_a_washer_profile(marker, metadata):
    assert not uses_cbdo_profile(metadata | {marker: True})


@pytest.mark.parametrize("phase", [99, 239, 255])
@pytest.mark.parametrize("encode", [int, str])
def test_unrecognized_phase_is_scoped(phase, encode):
    payload = _status(PrPh=encode(phase))["statusLavatrice"]
    with pytest.raises(ValueError):
        WashingMachineStatus.from_json(payload)
    status = WashingMachineStatus.from_json(payload, remaining_time_in_minutes=True)
    assert payload["PrPh"] == encode(phase)
    assert status.unrecognized_phase == phase
    assert not status.remote_control


@pytest.mark.parametrize("reply", ["ERROR", "NO GET"])
async def test_http_success_does_not_override_cbdo_refusal(hass, aioclient_mock, reply):
    entry, _ = await _load(hass, aioclient_mock, 4, _METADATA)
    client = hass.data[DOMAIN][entry.entry_id][DATA_KEY_CLIENT]
    aioclient_mock.clear_requests()
    aioclient_mock.get("http://192.168.22.4/http-write.json", json={"response": reply})
    with pytest.raises(CandyCommandRejected, match=reply):
        await client.send_command("Write=1&StSt=1")
    assert [c[1].path for c in aioclient_mock.mock_calls] == ["/http-write.json"]


@pytest.mark.parametrize("event", ["unknown", "no_get", "mixed", "unrelated"])
@pytest.mark.parametrize("running", [False, True])
async def test_cbdo_recovers_only_on_real_status(hass, aioclient_mock, event, running):
    state = {"MachMd": "2", "PrPh": "1", "RemTime": "49"} if running else {}
    _, coord = await _load(
        hass, aioclient_mock, 7, _METADATA, Det="1", Soft="0", **state
    )
    previous = coord.last_successful_read
    aioclient_mock.clear_requests()
    broken = {
        "unknown": _status(PrPh="239"),
        "no_get": {"response": "NO GET"},
        "mixed": _status() | {"statusTD": {}},
        "unrelated": {"statusTD": {}},
    }
    url = "http://192.168.22.7/http-read.json"
    aioclient_mock.get(url, json=broken[event])
    await coord.async_refresh()
    assert not coord.status_fresh
    assert not any("autodose" in key for key in hass.states.async_entity_ids())
    assert coord.last_successful_read == previous
    # Standby takes the single-read path. During a cycle, only NO GET is retryable.
    if event == "no_get":
        assert coord.last_update_success and not coord.status_confirmed
    assert [c[1].path for c in aioclient_mock.mock_calls] == ["/http-read.json"] * (
        3 if event == "no_get" and running else 1
    )
    aioclient_mock.clear_requests()
    aioclient_mock.get(
        url,
        json=_status(
            Det="0", Soft="1", MachMd="5", DelVal="2", RemTime="129", DryT="3"
        ),
    )
    await coord.async_refresh()
    assert coord.last_update_success and coord.status_fresh
    assert coord.data.remaining_minutes == 129
    assert coord.data.delay_value == 120
    assert coord.wash_scheduled_start == coord.last_successful_read + timedelta(hours=2)
    assert [c[1].path for c in aioclient_mock.mock_calls] == ["/http-read.json"]


def test_catalog_fallback_is_local_to_cbdo():
    recipe = DownloadableProgram(
        position=33,
        name="DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_NEW_CLOTHES",
        parent=6,
        temperature=20,
        spin_speed=1000,
        soil_level=2,
        options=0,
        steam=0,
        translations={"en": "New Clothes"},
        category_translations={"en": "Special"},
        description_translations={"en": "New clothes."},
    )

    def standard(name):
        return {
            "program": {
                "position": 5,
                "name": "DUAL_WM_WD_PROGRAM_NAME_" + name,
                "command_parameters": [
                    {
                        "command_parameter": {
                            "name": "selector_position",
                            "validation": "4",
                        }
                    }
                ],
            }
        }

    rapid, preferred = parse_wash_programs(
        [standard("RAPID_30"), standard("RAPID_30_MIN")]
    )
    assert not resolve_downloadable_programs([recipe], [rapid])
    assert resolve_downloadable_programs([recipe], [rapid], cbdo=True) == [
        (recipe, rapid)
    ]
    assert resolve_downloadable_programs([recipe], [rapid, preferred], cbdo=True) == [
        (recipe, preferred)
    ]
    assert not resolve_downloadable_programs([recipe], [rapid])


@pytest.mark.parametrize("remote", [True, False])
async def test_cbdo_program_filter_independent_of_missing_dose_channels(
    hass, aioclient_mock, remote
):
    """3D_DUAL does not require the separate autodose capability."""
    entry, coord = await _load(
        hass, aioclient_mock, 25, _METADATA, WiFiStatus="1" if remote else "0"
    )
    assert coord.status_fresh
    assert not any("autodose" in key for key in hass.states.async_entity_ids())

    def current():
        return _state(hass, entry, "switch", UNIQUE_ID_WASH_NFC_SWITCH)

    aioclient_mock.clear_requests()
    if not remote:
        assert current().state == "unavailable"
    else:
        assert current().state == "off"
        for state in ("on", "off"):
            await hass.services.async_call(
                "switch",
                f"turn_{state}",
                {"entity_id": current().entity_id},
                blocking=True,
            )
            await hass.async_block_till_done()
            assert current().state == state
    assert not aioclient_mock.mock_calls


@pytest.mark.parametrize("data", [_METADATA, _LOCAL], ids=["full", "local"])
@pytest.mark.parametrize(
    ("code", "label"),
    [
        ("0", "no_dry"),
        ("1", "extra_dry"),
        ("2", "cupboard_dry"),
        ("3", "iron_dry"),
        ("5", "120_minutes"),
        ("6", "90_minutes"),
        ("7", "60_minutes"),
        ("8", "30_minutes"),
    ],
)
async def test_cbdo_target_sensor_with_or_without_cloud(
    hass, aioclient_mock, data, code, label
):
    """DryT follows the selected model even when the interface is absent locally."""
    config = data | {CONF_KEY_PROGRAMS: []} if data == _LOCAL else data
    entry, coord = await _load(
        hass,
        aioclient_mock,
        26,
        config,
        MachMd="5",
        DelVal="2",
        RemTime="129",
        DryT=code,
    )
    assert coord.data.dry_target.code == int(code)
    assert _state(hass, entry, "sensor", UNIQUE_ID_WASH_DRY_TARGET).state == label
    assert not [c for c in aioclient_mock.mock_calls if c[1].path == "/http-write.json"]


@pytest.mark.parametrize("mode", [_METADATA, _LOCAL], ids=["full", "local"])
async def test_cbdo_cache_is_bounded_even_with_persistent_no_get(
    hass, aioclient_mock, freezer, mode
):
    _, coord = await _load(
        hass, aioclient_mock, 28, mode, MachMd="2", PrPh="2", RemTime="45"
    )
    last_read = coord.last_successful_read
    aioclient_mock.clear_requests()
    url = "http://192.168.22.28/http-read.json"
    aioclient_mock.get(url, json={"response": "NO GET"})
    freezer.tick(timedelta(seconds=359))
    await coord.async_refresh()
    assert coord.last_update_success and not coord.status_fresh
    assert coord.data.remaining_minutes == 45
    assert coord.last_successful_read == last_read
    freezer.tick(timedelta(seconds=1))
    await coord.async_refresh()
    assert not coord.last_update_success and not coord.status_fresh
    assert coord.last_successful_read == last_read
    assert [c[1].path for c in aioclient_mock.mock_calls] == ["/http-read.json"] * 6
    aioclient_mock.clear_requests()
    aioclient_mock.get(url, json=_status(MachMd="2", PrPh="2", RemTime="39"))
    await coord.async_refresh()
    assert coord.last_update_success and coord.status_fresh
    assert coord.data.remaining_minutes == 39
    assert coord.last_successful_read > last_read
    assert [c[1].path for c in aioclient_mock.mock_calls] == ["/http-read.json"]


@pytest.mark.parametrize("phase", ["-1", "256", "NaN"])
@pytest.mark.parametrize("profiled", [True, False])
def test_bad_phase_cannot_enter_register_parser(phase, profiled):
    data = _status(PrPh=phase)["statusLavatrice"]
    with pytest.raises(ValueError):
        WashingMachineStatus.from_json(data, remaining_time_in_minutes=profiled)
    assert data["PrPh"] == phase


@pytest.mark.parametrize("event", ["valid", "timeout", "refused", "invalid", "null"])
async def test_cbdo_first_target_after_start(
    hass, aioclient_mock, caplog, freezer, event
):
    """Observe exactly one target. Never report arbitrary payload or query text."""
    entry, _ = await _load(hass, aioclient_mock, 31, _METADATA)
    client = hass.data[DOMAIN][entry.entry_id][DATA_KEY_CLIENT]
    caplog.set_level(logging.DEBUG, logger="custom_components.vz_candy.washer_start")
    aioclient_mock.clear_requests()
    host = "http://192.168.22.31"
    aioclient_mock.get(
        host + "/http-write.json",
        json={"response": "ERROR" if event == "refused" else "SUCCESS"},
    )
    command = "Write=1&StSt=1&PrNm=1&Dry=3&Private=VX_CANARY"
    if event == "refused":
        with pytest.raises(CandyCommandRejected):
            await client.send_washer_start(command)
    else:
        await client.send_washer_start(command)
    assert len(aioclient_mock.mock_calls) == 1
    assert aioclient_mock.mock_calls[0][1].query["Dry"] == "3"
    pending = client._pending_washer_start
    assert pending is not None
    if event == "timeout":
        freezer.tick(timedelta(seconds=121))
    target = {"invalid": "VX_CANARY", "null": None, "refused": "0"}.get(event, "3")
    if event == "valid":
        aioclient_mock.get(host + "/http-read.json", json={"response": "NO GET"})
        await client.fetch_raw_status()
        assert client._pending_washer_start == pending
    for result in (target, "2"):
        aioclient_mock.clear_requests()
        aioclient_mock.get(host + "/http-read.json", json=_status(DryT=result))
        await client.fetch_raw_status()
        assert client._pending_washer_start is None
    logs = [
        r.getMessage()
        for r in caplog.records
        if r.name == "custom_components.vz_candy.washer_start"
    ]
    assert len(logs) == 2 and all(pending[0] in line for line in logs)
    assert "VX_CANARY" not in str(logs)
    outcome = (
        "firmware_rejected:ERROR"
        if event == "refused"
        else "http_200_without_rejection"
    )
    assert f"Dry=3 outcome={outcome}" in logs[0]
    expected = {
        "invalid": "invalid",
        "null": "null",
        "refused": "0",
        "timeout": "not_observed",
    }.get(event, "3")
    assert logs[1].endswith("first_DryT=" + expected)


async def test_cbdo_recipe_removed_returns_to_standard_settings(hass, aioclient_mock):
    """A local program change must not send a command or retain recipe settings."""
    with (
        patch(
            "custom_components.vz_candy.select.load_downloadable_programs",
            return_value=_NFC_PROGRAMS,
        ),
        patch(
            "custom_components.vz_candy.button.load_downloadable_programs",
            return_value=_NFC_PROGRAMS,
        ),
    ):
        entry, _ = await _load(hass, aioclient_mock, 33, _METADATA)

    def option(uid):
        return _state(hass, entry, "select", uid)

    switch = _state(hass, entry, "switch", UNIQUE_ID_WASH_NFC_SWITCH)
    aioclient_mock.clear_requests()
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": switch.entity_id}, blocking=True
    )
    await hass.async_block_till_done()
    recipe = "Home Care - Tablecloths"
    assert recipe in option(UNIQUE_ID_WASH_PROGRAM_SELECT).attributes["options"]
    await hass.services.async_call(
        "select",
        "select_option",
        {
            "entity_id": option(UNIQUE_ID_WASH_PROGRAM_SELECT).entity_id,
            "option": recipe,
        },
        blocking=True,
    )
    assert option(UNIQUE_ID_WASH_TEMP_SELECT).state == "60"
    assert option(UNIQUE_ID_WASH_SPIN_SELECT).state == "unavailable"
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": switch.entity_id}, blocking=True
    )
    await hass.async_block_till_done()
    assert option(UNIQUE_ID_WASH_PROGRAM_SELECT).state == "Whites"
    assert recipe not in option(UNIQUE_ID_WASH_PROGRAM_SELECT).attributes["options"]
    assert option(UNIQUE_ID_WASH_TEMP_SELECT).state == "40"
    assert option(UNIQUE_ID_WASH_SPIN_SELECT).state == "800"
    assert not aioclient_mock.mock_calls


@pytest.mark.parametrize("reply", [" ERROR ", "no get", "ERROR", "NO GET"])
async def test_cbdo_plain_text_rejection_without_resend(hass, aioclient_mock, reply):
    entry, _ = await _load(hass, aioclient_mock, 34, _METADATA)
    client = hass.data[DOMAIN][entry.entry_id][DATA_KEY_CLIENT]
    aioclient_mock.clear_requests()
    aioclient_mock.get("http://192.168.22.34/http-write.json", text=reply)
    with pytest.raises(CandyCommandRejected) as exc:
        await client.send_command("Write=1&StSt=1&PrNm=1&Dry=3")
    assert exc.value.response == reply.strip().upper()
    assert [c[1].path for c in aioclient_mock.mock_calls] == ["/http-write.json"]
