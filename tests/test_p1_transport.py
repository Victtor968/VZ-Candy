"""Count actual HTTP deliveries, including retries hidden inside ClientSession.get."""

import json
from unittest.mock import AsyncMock, Mock

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vz_candy import client, const as c

from .common import TEST_IP
from .test_release_guardrails import _button, _press
from .test_review_findings import _CBDO, _FULL_CONTROL, _get_state
from .test_write_entities_washing_machine import _IDLE_JSON


@pytest.mark.parametrize("lost", [True, False], ids=["lost", "delivered"])
@pytest.mark.parametrize("action", ["immediate", "delay", "stop", "cancel"])
@pytest.mark.usefixtures("socket_enabled")
async def test_one_delivery_per_press(hass, monkeypatch, action, lost):
    """Use only the loopback server and the real session created during setup."""
    received = []
    state = json.loads(_IDLE_JSON)
    washing = action == "stop"
    cancel = action == "cancel"
    starting = not (washing or cancel)
    if washing:
        state["statusLavatrice"].update(MachMd="2", PrPh="2")
    elif cancel:
        state["statusLavatrice"].update(MachMd="5", DelVal="2")

    async def reply(request):
        assert request.remote == "127.0.0.1"
        if request.path == "/http-read.json":
            return web.json_response(state)
        if request.path == "/http-prepareStatistics.json":
            return web.json_response({"response": "ERROR"})
        assert request.path == "/http-write.json"
        received.append(dict(request.query))
        if lost and len(received) == 1:
            request.transport.close()
        return web.json_response({"response": "SUCCESS"})

    app = web.Application()
    app.router.add_get("/{endpoint}", reply)
    async with TestServer(app, host="127.0.0.1") as server:
        local = f"127.0.0.1:{server.port}"

        def redirect(build):
            return lambda _ip, *args, **kwargs: build(local, *args, **kwargs)

        for key in (
            "_write_url",
            "_status_url",
            "_prepare_statistics_url",
            "_statistics_url",
        ):
            monkeypatch.setattr(client, key, redirect(getattr(client, key)))
        entry = MockConfigEntry(
            domain=c.DOMAIN,
            data=_CBDO
            | _FULL_CONTROL
            | {
                "ip_address": TEST_IP,
                c.CONF_KEY_USE_ENCRYPTION: False,
            },
        )
        entry.add_to_hass(hass)
        shared = async_get_clientsession(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        data = hass.data[c.DOMAIN][entry.entry_id]
        coord = data[c.DATA_KEY_COORDINATOR]
        if action == "delay":
            delay = _get_state(
                hass, "number", c.UNIQUE_ID_WASH_DELAY_NUMBER, entry.entry_id
            )
            await hass.services.async_call(
                "number",
                "set_value",
                {"entity_id": delay.entity_id, "value": 120},
                blocking=True,
            )
        uid = (
            c.UNIQUE_ID_WASH_START_BUTTON if starting else c.UNIQUE_ID_WASH_STOP_BUTTON
        )
        assert _button(hass, entry, uid).state != "unavailable"
        assert not received
        error = None
        try:
            await _press(hass, entry, uid)
        except HomeAssistantError as exc:
            error = exc
        assert len(received) == 1
        query = received[0]
        assert query["Write"] == "1"
        if action == "delay":
            assert (
                query["DelVl"] == "2" and query["DelMd"] == "1" and "StSt" not in query
            )
        else:
            assert query["StSt"] == ("1" if starting else "0")
        assert (error is not None) is lost
        if lost:
            assert "not confirmed" in str(error)
        assert coord.start_interlock.pending is starting
        assert not data[c.DATA_KEY_WRITE_PENDING]
        assert coord.status_fresh
        if starting:
            assert _button(hass, entry).state == "unavailable"
        dedicated = coord.client.session
        assert dedicated is not shared
        assert await hass.config_entries.async_unload(entry.entry_id)
        assert dedicated.closed and not shared.closed


@pytest.mark.parametrize(
    "failure", [aiohttp.ClientOSError(), aiohttp.ServerDisconnectedError()]
)
async def test_write_only_cuts_off_the_retry_signal(failure):
    """Keep normal GET retries and an unambiguous initial connect error intact."""
    request = Mock()
    handler = AsyncMock(side_effect=failure)
    request.url.path = "/http-read.json"
    with pytest.raises(type(failure)) as caught:
        await client.prevent_write_replay(request, handler)
    assert caught.value is failure
    request.url.path = "/http-write.json"
    with pytest.raises(aiohttp.ClientError, match="outcome unknown") as unknown:
        await client.prevent_write_replay(request, handler)
    assert type(unknown.value) is aiohttp.ClientError
    refused = aiohttp.ClientConnectorError(Mock(), OSError("offline"))
    handler.side_effect = refused
    with pytest.raises(aiohttp.ClientConnectorError) as caught:
        await client.prevent_write_replay(request, handler)
    assert caught.value is refused
    assert handler.await_count == 3
