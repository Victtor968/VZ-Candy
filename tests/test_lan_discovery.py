"""Exercise bounded LAN discovery through genuine configuration and status decoding."""

import asyncio
import json
from unittest.mock import AsyncMock, patch

import aiohttp
from homeassistant.components.network.models import Adapter
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import probatio as vol
import pytest

from custom_components.vz_candy import config_flow
from custom_components.vz_candy.client import cloud_setup, discovery
from custom_components.vz_candy.client.codec import _xor_encrypt
from custom_components.vz_candy.const import DOMAIN

from .common import TEST_IP
from .test_automatic_setup import _CREDENTIALS, cloud_calls, cloud_replies
from .test_remote_button_guards import _writes
from .test_setup import _CATALOG, _FORM, _KEY, candy_entry, configure, stub
from .test_write_entities_washing_machine import _IDLE_JSON

_AUTO_DISCOVERY = dict(_FORM, ip_address="", password="", automatic=True)


def adapter(ip: str, prefix: int, *, enabled=True, default=True) -> Adapter:
    return {
        "name": "test-adapter",
        "index": 1,
        "enabled": enabled,
        "default": default,
        "auto": True,
        "ipv4": [{"address": ip, "network_prefix": prefix}],
        "ipv6": [],
    }


def endpoint(address):
    return f"http://{address}/http-read.json?encrypted=1"


@pytest.mark.parametrize(
    ("prefix", "first", "last", "total"),
    [
        (28, "192.168.10.65", "192.168.10.78", 13),
        (24, "192.168.10.1", "192.168.10.254", 253),
        (16, "192.168.10.1", "192.168.10.254", 253),
        (32, None, None, 0),
    ],
)
def test_discovery_uses_actual_connected_prefix(prefix, first, last, total):
    result = discovery.candidate_addresses([adapter("192.168.10.70", prefix)])
    assert len(result) == total
    assert "192.168.10.70" not in result
    if total:
        assert (result[0], result[-1]) == (first, last)


def test_discovery_prefers_enabled_default_and_deduplicates():
    result = discovery.candidate_addresses(
        [
            adapter("10.0.5.2", 30, default=False),
            adapter("192.168.10.2", 29),
            adapter("192.168.10.3", 29, default=False),
            adapter("172.16.0.1", 24, enabled=False),
            adapter("8.8.8.8", 24),
            adapter("169.254.1.1", 24),
            adapter("127.0.0.1", 8),
        ]
    )
    assert result == [
        "192.168.10.1",
        "192.168.10.4",
        "192.168.10.5",
        "192.168.10.6",
        "10.0.5.1",
    ]


def test_discovery_caps_multiple_networks():
    addresses = discovery.candidate_addresses(
        [adapter(f"192.168.{i}.1", 24) for i in range(4)]
    )
    assert len(addresses) == discovery._MAX_ADDRESSES
    assert len(set(addresses)) == len(addresses)
    assert all(not value.startswith("192.168.3.") for value in addresses)


@pytest.mark.parametrize("ciphertext", [False, True])
async def test_probe_identifies_washer_read_only(hass, aioclient_mock, ciphertext):
    content = _xor_encrypt(_IDLE_JSON, _KEY) if ciphertext else _IDLE_JSON
    aioclient_mock.get(endpoint(TEST_IP), text=content)
    result = await discovery._probe(
        hass, async_get_clientsession(hass), TEST_IP, asyncio.Semaphore(1)
    )
    assert result == TEST_IP
    (call,) = aioclient_mock.mock_calls
    assert call[1].path == "/http-read.json" and call[1].query["encrypted"] == "1"
    assert not _writes(aioclient_mock)


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (200, '{"statusTD":{}}'),
        (200, '{"statusLavatrice":{}}'),
        (200, '{"response":"NO GET"}'),
        (200, "not hex"),
        (200, "a" * 17000),
        (200, "a" * 70000),
        (200, json.dumps(json.loads(_IDLE_JSON) | {"statusTD": {}})),
        (200, json.dumps(json.loads(_IDLE_JSON) | {"response": "ERROR"})),
        (
            200,
            json.dumps(
                {
                    "statusLavatrice": json.loads(_IDLE_JSON)["statusLavatrice"]
                    | {"PrPh": "254"}
                }
            ),
        ),
        (302, _IDLE_JSON),
        (503, _IDLE_JSON),
    ],
)
async def test_probe_refuses_nonwasher_and_unusable_telemetry(
    hass, aioclient_mock, status, body
):
    aioclient_mock.get(endpoint(TEST_IP), status=status, text=body)
    result = await discovery._probe(
        hass, async_get_clientsession(hass), TEST_IP, asyncio.Semaphore(1)
    )
    assert result is None
    assert aioclient_mock.call_count == 1 and not _writes(aioclient_mock)


@pytest.mark.parametrize("error", [TimeoutError, aiohttp.ClientConnectionError])
async def test_probe_offline_hosts_are_misses(hass, aioclient_mock, error):
    aioclient_mock.get(endpoint(TEST_IP), exc=error())
    assert (
        await discovery._probe(
            hass, async_get_clientsession(hass), TEST_IP, asyncio.Semaphore(1)
        )
        is None
    )


async def test_probe_skips_active_controller_and_public_address(hass, aioclient_mock):
    candy_entry(hass, active=True)
    session = async_get_clientsession(hass)
    for address in (TEST_IP, "8.8.8.8"):
        assert (
            await discovery._probe(hass, session, address, asyncio.Semaphore(1)) is None
        )
    assert not aioclient_mock.mock_calls


async def test_discover_real_candidates_on_small_simulated_lan(hass, aioclient_mock):
    # /30 with HA at .1 and one candidate at .2.
    address = "192.168.100.2"
    aioclient_mock.get(endpoint(address), text=_xor_encrypt(_IDLE_JSON, _KEY))
    with patch.object(
        discovery, "async_get_adapters", return_value=[adapter("192.168.100.1", 30)]
    ):
        assert await discovery.discover_washers(
            hass, async_get_clientsession(hass)
        ) == (address,)
    assert aioclient_mock.call_count == 1
    assert not _writes(aioclient_mock)


async def test_discover_filters_misses(hass, aioclient_mock):
    with patch.object(
        discovery, "async_get_adapters", return_value=[adapter("192.168.100.1", 30)]
    ):
        aioclient_mock.get(endpoint("192.168.100.2"), status=503)
        assert (
            await discovery.discover_washers(hass, async_get_clientsession(hass)) == ()
        )
    assert aioclient_mock.call_count == 1


async def test_discovery_has_no_network_if_no_enabled_adapter(hass, aioclient_mock):
    with patch.object(discovery, "async_get_adapters", return_value=[]):
        assert (
            await discovery.discover_washers(hass, async_get_clientsession(hass)) == ()
        )
    assert not aioclient_mock.mock_calls


@pytest.mark.parametrize("automatic", [False, True])
async def test_select_detected_address_then_recover_key(
    hass, aioclient_mock, automatic
):
    stub(aioclient_mock)
    with patch.object(
        config_flow, "discover_washers", return_value=(TEST_IP, "192.168.10.22")
    ) as scan:
        result = await configure(hass, dict(_AUTO_DISCOVERY, automatic=automatic))
        assert result["step_id"] == "discovered"
        assert scan.await_count == 1
        assert not aioclient_mock.mock_calls
        assert not hass.config_entries.async_entries(DOMAIN)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={"ip_address": TEST_IP}
        )
    assert result["type"] == "create_entry", result.get("errors")
    entry = result["result"]
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data["ip_address"] == TEST_IP and entry.data["password"] == _KEY
    assert not _writes(aioclient_mock)
    assert not cloud_calls(aioclient_mock)


async def test_discovery_then_cloud_catalog_and_offline_reload(hass, aioclient_mock):
    stub(aioclient_mock)
    cloud_replies(aioclient_mock)
    with patch.object(config_flow, "discover_washers", return_value=(TEST_IP,)):
        result = await configure(hass, dict(_AUTO_DISCOVERY, control=True))
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={"ip_address": TEST_IP}
    )
    assert result["step_id"] == "cloud"
    assert not cloud_calls(aioclient_mock)
    with patch.object(
        cloud_setup,
        "ClientSession",
        side_effect=lambda **_kwargs: aioclient_mock.create_session(hass.loop),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input=_CREDENTIALS
        )
    assert result["type"] == "create_entry"
    entry = result["result"]
    await hass.async_block_till_done()
    assert entry.data["simply_fi_programs"]
    assert len(cloud_calls(aioclient_mock)) == 4
    aioclient_mock.clear_requests()
    stub(aioclient_mock)
    with patch.object(
        config_flow, "discover_washers", side_effect=AssertionError("Runtime discovery")
    ):
        assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert not cloud_calls(aioclient_mock) and not _writes(aioclient_mock)


async def test_discovery_keeps_supplied_key_and_manual_catalog(hass, aioclient_mock):
    stub(aioclient_mock)
    with patch.object(config_flow, "discover_washers", return_value=(TEST_IP,)):
        result = await configure(
            hass, dict(_FORM, ip_address="", control=True, catalog=json.dumps(_CATALOG))
        )
    with patch.object(
        config_flow,
        "recover_washer_key",
        side_effect=AssertionError("Manual key recovery"),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input={"ip_address": TEST_IP}
        )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert result["result"].state is ConfigEntryState.LOADED
    assert not cloud_calls(aioclient_mock)


async def test_discovery_manual_fallback(hass, aioclient_mock):
    stub(aioclient_mock)
    with patch.object(config_flow, "discover_washers", return_value=(TEST_IP,)):
        result = await configure(hass, _AUTO_DISCOVERY)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={"ip_address": "manual"}
    )
    assert result["step_id"] == "user" and not aioclient_mock.mock_calls
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input=_FORM
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    "error", [None, TimeoutError, HomeAssistantError, OSError, ValueError]
)
async def test_empty_or_failed_discovery_returns_manual_form(
    hass, aioclient_mock, error
):
    with patch.object(
        config_flow, "discover_washers", return_value=(), side_effect=error
    ):
        result = await configure(hass, _AUTO_DISCOVERY)
    assert result["step_id"] == "user"
    assert result["errors"] == {
        "base": "discovery_failed" if error else "discovery_empty"
    }
    assert not aioclient_mock.mock_calls


async def test_unconfirmed_model_does_not_scan(hass, aioclient_mock):
    with patch.object(config_flow, "discover_washers", new_callable=AsyncMock) as scan:
        result = await configure(hass, dict(_AUTO_DISCOVERY, model=False))
    assert result["errors"] == {"base": "invalid"}
    scan.assert_not_awaited()
    assert not aioclient_mock.mock_calls


async def test_selection_rejects_addresses_not_discovered(hass, aioclient_mock):
    flow = config_flow.ConfigFlow()
    flow.hass = hass
    flow._discovery = (_AUTO_DISCOVERY, (TEST_IP,))
    result = await flow.async_step_discovered({"ip_address": "8.8.8.8"})
    assert result["errors"] == {"base": "invalid"}
    assert not aioclient_mock.mock_calls
    assert (await flow.async_step_discovered())["reason"] == "discovery_not_ready"


async def test_real_discovery_flow_then_local_key_recovery(hass, aioclient_mock):
    stub(aioclient_mock)
    with patch.object(
        discovery, "async_get_adapters", return_value=[adapter("192.168.0.65", 30)]
    ):
        result = await configure(hass, _AUTO_DISCOVERY)
    assert result["step_id"] == "discovered"
    assert aioclient_mock.call_count == 1
    assert not hass.config_entries.async_entries(DOMAIN)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input={"ip_address": TEST_IP}
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data["ip_address"] == TEST_IP
    assert entry.data["password"] == _KEY
    assert not cloud_calls(aioclient_mock) and not _writes(aioclient_mock)


async def test_discovery_limits_concurrent_requests(hass, aioclient_mock, monkeypatch):
    monkeypatch.setattr(discovery, "_MAX_CONCURRENT", 2)
    active = peak = 0

    def register(address):
        async def hold(*_args):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            try:
                # Yield to the other request workers while this probe is active.
                await asyncio.sleep(0)
                await asyncio.sleep(0)
                return response
            finally:
                active -= 1

        response = aioclient_mock.request(
            "get", endpoint(address), status=503, side_effect=hold
        )

    addresses = discovery.candidate_addresses([adapter("192.168.100.1", 29)])
    for address in addresses:
        register(address)
    with patch.object(
        discovery, "async_get_adapters", return_value=[adapter("192.168.100.1", 29)]
    ):
        assert (
            await discovery.discover_washers(hass, async_get_clientsession(hass)) == ()
        )
    assert aioclient_mock.call_count == len(addresses)
    assert peak == 2 and active == 0


async def test_discovery_timeout_keeps_confirmed_candidates_and_cancels_pending(
    hass, aioclient_mock, monkeypatch
):
    monkeypatch.setattr(discovery, "_DISCOVERY_TIMEOUT", 0.03)
    cancelled = set()
    first = "192.168.100.2"

    async def probe(_hass, _session, address, _limiter):
        if address == first:
            return address
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.add(address)

    adapters = [adapter("192.168.100.1", 29)]
    expected = set(discovery.candidate_addresses(adapters)) - {first}
    with (
        patch.object(discovery, "async_get_adapters", return_value=adapters),
        patch.object(discovery, "_probe", side_effect=probe),
    ):
        assert await discovery.discover_washers(
            hass, async_get_clientsession(hass)
        ) == (first,)
    assert cancelled == expected
    assert not aioclient_mock.mock_calls


async def test_discovery_timeout_before_adapter_list(hass, aioclient_mock, monkeypatch):
    monkeypatch.setattr(discovery, "_DISCOVERY_TIMEOUT", 0.01)

    async def blocked(_hass):
        await asyncio.Event().wait()

    with (
        patch.object(discovery, "async_get_adapters", side_effect=blocked),
        pytest.raises(TimeoutError),
    ):
        await discovery.discover_washers(hass, async_get_clientsession(hass))
    assert not aioclient_mock.mock_calls


async def test_real_washer_latency_fits_probe_timeout(hass, aioclient_mock):
    # Measured real CBDO idle response: about 1.66 seconds; exercise the
    # actual request context with a delayed simulated response.
    async def delayed(*_args):
        await asyncio.sleep(1.7)
        return response

    response = aioclient_mock.request(
        "get",
        endpoint(TEST_IP),
        text=_xor_encrypt(_IDLE_JSON, _KEY),
        side_effect=delayed,
    )
    assert discovery._PROBE_TIMEOUT.total >= 1.7
    assert discovery._PROBE_TIMEOUT.sock_read >= 1.7
    assert (
        await discovery._probe(
            hass, async_get_clientsession(hass), TEST_IP, asyncio.Semaphore(1)
        )
        == TEST_IP
    )
    assert aioclient_mock.call_count == 1


def test_reconfigure_retains_required_address():
    with pytest.raises(vol.Invalid):
        config_flow._RECONFIGURE_SCHEMA(
            {"model": True, "control": False, "automatic": True}
        )
