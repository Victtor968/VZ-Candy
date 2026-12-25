import asyncio
from datetime import timedelta
import json
from unittest.mock import patch

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.vz_candy.button import WashStopButton
from custom_components.vz_candy.client.model import MachineState
from custom_components.vz_candy.const import (
    CONF_KEY_DEVICE_MODEL,
    CONF_KEY_INTERFACE_TYPE,
    CONF_KEY_IS_WASHER_DRYER,
    CONF_KEY_MODE,
    CONF_KEY_PROGRAMS,
    DATA_KEY_CLIENT,
    DATA_KEY_COORDINATOR,
    DATA_KEY_STATS_COORDINATOR,
    DATA_KEY_WRITE_PENDING,
    DOMAIN,
    MODE_FULL_CONTROL,
    UNIQUE_ID_WASH_STOP_BUTTON,
)
from custom_components.vz_candy.status_coordinator import STATUS_CACHE_MAX_AGE

from .common import TEST_IP, init_integration
from .test_write_entities_washing_machine import _PROGRAMS

_PREPARE_URL = f"http://{TEST_IP}/http-prepareStatistics.json?encrypted=0"
_STATUS_URL = f"http://{TEST_IP}/http-read.json?encrypted=0"


_STATISTICS_URL = f"http://{TEST_IP}/http-getStatistics.json?encrypted=0"

_WRITE_URL = f"http://{TEST_IP}/http-write.json"

_INITIAL_STATISTICS = '{"statusCounters":{"Temp0to30":"51"}}'

_CBDO = {
    CONF_KEY_DEVICE_MODEL: "CBDO485TWME/1-S",
    CONF_KEY_INTERFACE_TYPE: "3D_DUAL",
    CONF_KEY_IS_WASHER_DRYER: True,
}

_FULL_CONTROL = {CONF_KEY_MODE: MODE_FULL_CONTROL, CONF_KEY_PROGRAMS: _PROGRAMS}


def _status(mode: int, *, remaining: int = 0) -> dict:
    return {
        "statusLavatrice": {
            "MachMd": str(mode),
            "WiFiStatus": "1",
            "Err": "0",
            "Pr": "1",
            "PrPh": "2" if mode == 2 else "0",
            "PrCode": "136",
            "Temp": "40",
            "SpinSp": "8",
            "RemTime": str(remaining),
            "Det": "0",
            "Soft": "1",
        }
    }


def _get_state(
    hass: HomeAssistant, platform: str, unique_id: str, entry_id: str
) -> State:
    entity_id = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, unique_id.format(entry_id)
    )
    assert entity_id is not None
    state = hass.states.get(entity_id)
    assert state is not None
    return state


@pytest.mark.parametrize("stale_by", ["age", "no_get", "statistics"])
async def test_point_3_stop_accepts_recent_cached_status_and_waits_for_statistics(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer,
    stale_by: str,
) -> None:
    running = _status(2, remaining=49)
    entry = await init_integration(
        hass,
        aioclient_mock,
        json.dumps(running),
        _INITIAL_STATISTICS,
        _FULL_CONTROL | _CBDO,
    )
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator, client = data[DATA_KEY_COORDINATOR], data[DATA_KEY_CLIENT]
    button = WashStopButton(coordinator, entry, client)
    button.hass = hass
    assert button.available

    started = asyncio.Event()
    queued = asyncio.Event()
    release = asyncio.Event()
    real_fetch = client._fetch_and_decode_endpoint_unlocked
    real_send = client.send_command

    async def hold_statistics(url):
        if url != _STATISTICS_URL:
            return await real_fetch(url)
        assert client._lock.locked()
        started.set()
        await release.wait()
        return json.loads(_INITIAL_STATISTICS)

    async def observe_stop(query):
        queued.set()
        await real_send(query)

    with (
        patch.object(
            client, "_fetch_and_decode_endpoint_unlocked", side_effect=hold_statistics
        ),
        patch.object(client, "send_command", side_effect=observe_stop),
    ):
        stats_task = None
        stop_task = None
        try:
            if stale_by == "age":
                freezer.tick(timedelta(seconds=91))
                coordinator.async_update_listeners()
            elif stale_by == "no_get":
                aioclient_mock.clear_requests()
                aioclient_mock.get(_STATUS_URL, json={"response": "NO GET"})
                await coordinator.async_refresh()
            else:
                stats_task = asyncio.create_task(
                    data[DATA_KEY_STATS_COORDINATOR].async_request_refresh()
                )
                await asyncio.wait_for(started.wait(), timeout=5)
                assert coordinator.statistics_pending
                assert data[DATA_KEY_WRITE_PENDING] == 1

            assert coordinator.data.machine_state == MachineState.RUNNING
            assert coordinator.data.remote_control
            assert not coordinator.status_fresh
            assert button.available
            state = _get_state(
                hass, "button", UNIQUE_ID_WASH_STOP_BUTTON, entry.entry_id
            )
            assert state.state != STATE_UNAVAILABLE
            aioclient_mock.get(_WRITE_URL, json={"response": "SUCCESS"})
            stop_task = asyncio.create_task(
                hass.services.async_call(
                    "button", "press", {"entity_id": state.entity_id}, blocking=True
                )
            )
            await asyncio.wait_for(queued.wait(), timeout=5)
            if stats_task is not None:
                assert data[DATA_KEY_WRITE_PENDING] == 2
                assert not button.available
                assert all(
                    url.path != "/http-write.json"
                    for _, url, *_ in aioclient_mock.mock_calls
                )
        finally:
            release.set()
            for task in (stats_task, stop_task):
                if task is not None:
                    await asyncio.wait_for(task, timeout=5)

    writes = [
        url
        for _, url, *_ in aioclient_mock.mock_calls
        if url.path == "/http-write.json"
    ]
    assert len(writes) == 1
    assert writes[0].query["StSt"] == "0"


@pytest.mark.parametrize(
    "blocked_by", ["remote_off", "expired_status", "another_write"]
)
async def test_point_3_stop_keeps_remote_and_other_write_guards(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer,
    blocked_by: str,
) -> None:
    status = _status(2, remaining=49)
    if blocked_by == "remote_off":
        status["statusLavatrice"]["WiFiStatus"] = "0"
    entry = await init_integration(
        hass,
        aioclient_mock,
        json.dumps(status),
        _INITIAL_STATISTICS,
        _FULL_CONTROL | _CBDO,
    )
    data = hass.data[DOMAIN][entry.entry_id]
    button = WashStopButton(data[DATA_KEY_COORDINATOR], entry, data[DATA_KEY_CLIENT])
    button.hass = hass
    if blocked_by == "expired_status":
        freezer.tick(timedelta(seconds=STATUS_CACHE_MAX_AGE))
    if blocked_by == "another_write":
        data[DATA_KEY_WRITE_PENDING] = 1

    assert not button.available
    with pytest.raises(HomeAssistantError, match="Washer command is unavailable"):
        await button.async_press()
    assert all(
        url.path != "/http-write.json" for _, url, *_ in aioclient_mock.mock_calls
    )
