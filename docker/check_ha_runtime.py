"""Exercise the VZ Candy CBDO integration in the official Home Assistant image."""

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import timedelta
import json
import logging
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch

from aiohttp import ClientSession, ThreadedResolver, web
from homeassistant import data_entry_flow, loader
from homeassistant.bootstrap import async_from_config_dict
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigEntryState,
)
from homeassistant.const import CONF_IP_ADDRESS, CONF_PASSWORD, __version__
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from custom_components.vz_candy import client, const as c
from custom_components.vz_candy.client import discovery
from custom_components.vz_candy.client.codec import _xor_encrypt
from custom_components.vz_candy.const import (
    CONF_KEY_MODE,
    DATA_KEY_COORDINATOR,
    DATA_KEY_STATS_COORDINATOR,
    DOMAIN,
    UNIQUE_ID_WASH_CYCLE_STATUS,
    UNIQUE_ID_WASH_DRY_TOTAL_CYCLES,
    UNIQUE_ID_WASH_ERROR,
    UNIQUE_ID_WASH_REMAINING_TIME,
    UNIQUE_ID_WASH_TOTAL_CYCLES,
)

LOGGER = logging.getLogger(__name__)
COMPONENT = Path("/workspace/custom_components/vz_candy")


class LoopbackResolver(ThreadedResolver):
    """Provide the resolver lifecycle Home Assistant expects without multicast."""

    async def close(self) -> None:
        """Leave cleanup to Home Assistant's shutdown callback."""

    async def real_close(self) -> None:
        """Close the shared resolver at shutdown."""
        await super().close()


class Washer:
    """Serve a synthetic washer-dryer via the container's loopback interface."""

    def __init__(self) -> None:
        self.telemetry = {
            "WiFiStatus": "1",
            "Err": "255",
            "MachMd": "1",
            "Pr": "1",
            "PrPh": "0",
            "PrCode": "136",
            "SLevel": "0",
            "Temp": "40",
            "SpinSp": "8",
            "DelVal": "0",
            "RemTime": "0",
            "FillR": "0",
        }
        self.reject_statistics = False
        self.status_not_ready = False
        self.calls: Counter[str] = Counter()

    async def reply(self, request: web.Request) -> web.Response:
        self.calls[request.path] += 1
        match request.path:
            case "/http-write.json":
                number = self.calls[request.path]
                expected = {
                    1: "Write=1&Pa=0&Sel=0&PrNm=1&DelMd=1&DelVl=2&TmpTgt=30&TmpDf=40&SpdTgt=12&SpdDef=8&Stm=0&Dry=3&RecipeId=0&CheckUpState=0",
                    2: "Write=1&StSt=0&DelMd=0&PrNm=1",
                }
                if number not in expected or dict(request.query) != {
                    "encrypted": "1",
                    "data": _xor_encrypt(expected[number], "test-only-123456"),
                }:
                    return web.json_response({"response": "ERROR"})
                if number == 1:
                    self.telemetry.update(
                        MachMd="5",
                        PrPh="0",
                        Temp="30",
                        SpinSp="12",
                        DelVal="2",
                        DryT="3",
                        RemTime="129",
                    )
                else:
                    self.telemetry.update(
                        MachMd="1", DelVal="255", DryT="0", RemTime="0"
                    )
                return web.json_response({"response": "SUCCESS"})
            case "/http-read.json":
                if self.status_not_ready:
                    return web.json_response({"response": "NO GET"})
                return web.json_response({"statusLavatrice": self.telemetry})
            case "/http-prepareStatistics.json":
                return web.json_response(
                    {"response": "ERROR" if self.reject_statistics else "SUCCESS"}
                )
            case "/http-getStatistics.json":
                return web.json_response(
                    {
                        "statusCounters": {
                            "Temp0to30": "51",
                            "DryCotton60": "2",
                            "DrySynt60": "3",
                        }
                    }
                )
        raise web.HTTPNotFound


async def boot(config_dir: str) -> HomeAssistant:
    hass = HomeAssistant(config_dir)
    loader.async_setup(hass)
    hass.config.skip_pip = True
    assert (
        await async_from_config_dict({"http": {"server_host": "127.0.0.1"}}, hass)
        is hass
    )
    await hass.async_start()
    await hass.async_block_till_done()
    return hass


def sensor_state(hass: HomeAssistant, entry_id: str, unique_id: str):
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, unique_id.format(entry_id)
    )
    assert entity_id, unique_id
    state = hass.states.get(entity_id)
    assert state, entity_id
    return state


async def check_dashboard_resources() -> None:
    """Fetch only packaged dashboard assets from the running Core over loopback."""
    base = "http://127.0.0.1:8123/vz_candy/dashboard"
    assets = COMPONENT / "dashboard" / "frontend"
    async with ClientSession() as session:
        for path in sorted(assets.iterdir()):
            async with session.get(f"{base}/{path.name}") as response:
                assert response.status == 200, (path.name, response.status)
                assert await response.read() == path.read_bytes()
                assert "javascript" in response.headers["Content-Type"]
        async with session.get(f"{base}/view.it.json") as response:
            assert response.status == 404
    LOGGER.info("Bundled dashboard assets served by Core, private files excluded: PASS")


async def first_boot(config_dir: str, address: str, washer: Washer):
    hass = await boot(config_dir)
    try:
        assert not hass.config_entries.async_entries("candy")
        assert not hass.config_entries.async_entries(DOMAIN)
        flow = hass.config_entries.flow
        result = await flow.async_init(DOMAIN, context={"source": "user"})
        assert result["type"] is data_entry_flow.FlowResultType.FORM
        # The official image has no network adapter other than loopback in
        # this isolated test. Simulate a directly connected /30 with a single
        # candidate, and use the real HTTP transport to the local fixture.
        with (
            patch.object(
                discovery,
                "async_get_adapters",
                return_value=[
                    {
                        "name": "fixture-lan",
                        "index": 1,
                        "enabled": True,
                        "default": True,
                        "auto": True,
                        "ipv6": [],
                        "ipv4": [{"address": "192.168.10.69", "network_prefix": 30}],
                    }
                ],
            ),
            patch.object(
                discovery,
                "_status_url",
                lambda *_args, **_kwargs: (
                    "http://127.0.0.1:8765/http-read.json?encrypted=1"
                ),
            ),
        ):
            result = await flow.async_configure(
                result["flow_id"],
                user_input={
                    CONF_IP_ADDRESS: "",
                    CONF_PASSWORD: "test-only-123456",
                    "model": True,
                    "control": False,
                },
            )
        assert result["step_id"] == "discovered", result.get("errors")
        assert washer.calls["/http-read.json"] == 1
        assert not washer.calls["/http-write.json"]
        assert not hass.config_entries.async_entries(DOMAIN)
        result = await flow.async_configure(
            result["flow_id"], user_input={CONF_IP_ADDRESS: address}
        )
        LOGGER.info("Discovered private LAN washer using real loopback HTTP: PASS")
        assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY, (
            result.get("errors")
        )
        entry = result["result"]
        assert entry.data[CONF_KEY_MODE] == "read_only"
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED, entry.state
        await check_dashboard_resources()
        entries = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        registry_snapshot = {item.unique_id: item.entity_id for item in entries}
        assert (
            len(dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id))
            == 1
        )
        assert (
            sensor_state(hass, entry.entry_id, UNIQUE_ID_WASH_TOTAL_CYCLES).state
            == "51"
        )
        drying = sensor_state(hass, entry.entry_id, UNIQUE_ID_WASH_DRY_TOTAL_CYCLES)
        assert drying.state == "5", drying
        assert drying.attributes["cotton_cycles"] == 2
        assert drying.attributes["synthetic_cycles"] == 3

        coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
        error = sensor_state(hass, entry.entry_id, UNIQUE_ID_WASH_ERROR)
        assert error.state == "255", error
        assert error.attributes["firmware_code_interpretation"] == "unknown"
        for remaining in (14, 7, 1, 0):
            washer.telemetry.update(MachMd="2", PrPh="2", RemTime=str(remaining))
            await coordinator.async_refresh()
            await hass.async_block_till_done()
            timer = sensor_state(hass, entry.entry_id, UNIQUE_ID_WASH_REMAINING_TIME)
            assert timer.state == str(remaining), timer
            phase = sensor_state(hass, entry.entry_id, UNIQUE_ID_WASH_CYCLE_STATUS)
            assert phase.attributes["firmware_phase_code"] == 2
            assert phase.attributes["physical_phase_reliable"] is False
        assert timer.entity_id.startswith("sensor.bathroom_"), timer
        washer.status_not_ready = True
        last_confirmed = coordinator.last_successful_read
        await coordinator.async_refresh()
        assert not coordinator.status_fresh
        assert coordinator.last_successful_read == last_confirmed
        washer.status_not_ready = False
        await coordinator.async_refresh()
        assert coordinator.status_fresh
        assert coordinator.last_successful_read > last_confirmed
        LOGGER.info(
            "Setup, device, %d registered entities, counters, 14→0, phase, code 255 and NO GET recovery: PASS",
            len(entries),
        )
        return entry.entry_id, registry_snapshot
    finally:
        await hass.async_stop()


async def reconfigure(
    hass: HomeAssistant, entry: ConfigEntry, *, control: bool = False
) -> None:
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
            "remaining_time_soil_min": "49",
            "remaining_time_soil_medium": "49",
            "remaining_time_soil_max": "49",
        },
    }
    catalog = {
        "device_model": "CBDO485TWME/1-S",
        "interface_type": "3D_DUAL",
        "simply_fi_programs": [recipe],
    }
    flow = hass.config_entries.flow
    result = await flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    assert result["type"] is data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    old_coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]
    result = await flow.async_configure(
        result["flow_id"],
        user_input={
            CONF_IP_ADDRESS: "192.168.10.70",
            CONF_PASSWORD: "test-only-123456",
            "model": True,
            "control": control,
            **({"catalog": json.dumps(catalog)} if control else {}),
        },
    )
    assert result["type"] is data_entry_flow.FlowResultType.ABORT, result.get("errors")
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data[CONF_KEY_MODE] == ("full_control" if control else "read_only")
    assert (
        hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR] is not old_coordinator
    )


async def delayed_test(hass, entry, washer):
    """Press only synthetic loopback controls. Require firmware readback and UI convergence."""
    assert not washer.calls["/http-write.json"]
    await reconfigure(hass, entry, control=True)
    coordinator = hass.data[DOMAIN][entry.entry_id][DATA_KEY_COORDINATOR]

    def lookup(kind, pattern):
        entity_id = er.async_get(hass).async_get_entity_id(
            kind, DOMAIN, pattern.format(entry.entry_id)
        )
        assert entity_id and hass.states.get(entity_id), pattern
        return hass.states.get(entity_id)

    async def call(kind, operation, pattern, **data):
        await hass.services.async_call(
            kind,
            operation,
            {"entity_id": lookup(kind, pattern).entity_id, **data},
            blocking=True,
        )
        await hass.async_block_till_done()

    for uid, option in (
        (c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, "wash_and_dry"),
        (c.UNIQUE_ID_WASH_DRY_SELECT, "iron_dry"),
        (c.UNIQUE_ID_WASH_TEMP_SELECT, "30"),
        (c.UNIQUE_ID_WASH_SPIN_SELECT, "1200"),
    ):
        await call("select", "select_option", uid, option=option)
    await call("number", "set_value", c.UNIQUE_ID_WASH_DELAY_NUMBER, value=120)
    assert not washer.calls["/http-write.json"]
    assert lookup("sensor", c.UNIQUE_ID_WASH_ESTIMATED_DURATION).state == "129"
    LOGGER.info("Simulated Special 49 preview, Iron Dry, 129 min, zero writes: PASS")
    await call("button", "press", c.UNIQUE_ID_WASH_START_BUTTON)
    await coordinator.async_refresh()
    start = coordinator.wash_scheduled_start
    assert start is not None and abs(
        (start - coordinator.last_successful_read) - timedelta(hours=2)
    ) < timedelta(seconds=30)
    assert lookup("sensor", c.UNIQUE_ID_WASH_DELAY).state == "120"
    assert lookup("sensor", c.UNIQUE_ID_WASH_DRY_TARGET).state == "iron_dry"
    assert coordinator.data.remaining_minutes == 129
    assert lookup("sensor", c.UNIQUE_ID_WASH_ESTIMATED_DURATION).state == "129"
    await coordinator.async_refresh()
    assert coordinator.wash_scheduled_start == start
    LOGGER.info(
        "Simulated Special 49, DryT=3, RemTime=129, delay 120 and fixed start: PASS"
    )
    await call("button", "press", c.UNIQUE_ID_WASH_STOP_BUTTON)
    await coordinator.async_refresh()
    assert coordinator.wash_scheduled_start is None
    assert lookup("sensor", c.UNIQUE_ID_WASH_DELAY).state == "0"
    assert float(lookup("number", c.UNIQUE_ID_WASH_DELAY_NUMBER).state) == 120
    assert lookup("sensor", c.UNIQUE_ID_WASH_ESTIMATED_DURATION).state == "129"
    assert washer.calls["/http-write.json"] == 2
    LOGGER.info(
        "Simulated cancellation, zero confirmed delay, preview remains 120: PASS"
    )

    # Exercise the actual response stream and coordinator, with no appliance access.
    confirmed = coordinator.last_successful_read
    washer.telemetry["padding"] = "x" * 70_000
    await coordinator.async_refresh()
    assert not coordinator.status_fresh
    assert coordinator.last_successful_read == confirmed
    del washer.telemetry["padding"]
    washer.telemetry["MachMd"] = 1.5
    await coordinator.async_refresh()
    assert not coordinator.status_fresh
    assert coordinator.last_successful_read == confirmed
    washer.telemetry["MachMd"] = "1"
    await coordinator.async_refresh()
    assert coordinator.status_fresh
    assert washer.calls["/http-write.json"] == 2
    LOGGER.info(
        "Oversized and malformed real HTTP status, recovery without writes: PASS"
    )


async def second_boot(
    config_dir: str, entry_id: str, registry_snapshot: dict[str, str], washer: Washer
) -> None:
    washer.telemetry.update(MachMd="1", PrPh="0", RemTime="0")
    washer.reject_statistics = True
    stats_reads = washer.calls["/http-getStatistics.json"]
    hass = await boot(config_dir)
    try:
        entry = hass.config_entries.async_get_entry(entry_id)
        assert entry is not None
        assert entry.state is ConfigEntryState.LOADED, entry.state
        entries = er.async_entries_for_config_entry(er.async_get(hass), entry_id)
        assert {item.unique_id: item.entity_id for item in entries} == registry_snapshot
        stats = hass.data[DOMAIN][entry_id][DATA_KEY_STATS_COORDINATOR]
        await stats.async_refresh()
        await hass.async_block_till_done()
        wash = sensor_state(hass, entry_id, UNIQUE_ID_WASH_TOTAL_CYCLES)
        dry = sensor_state(hass, entry_id, UNIQUE_ID_WASH_DRY_TOTAL_CYCLES)
        assert wash.state == "51" and dry.state == "5", (wash, dry)
        assert wash.attributes["statistics_status"] == "firmware_rejected_cached"
        assert dry.attributes["cotton_cycles"] == 2, dry
        assert dry.attributes["synthetic_cycles"] == 3, dry
        assert washer.calls["/http-getStatistics.json"] == stats_reads
        LOGGER.info(
            "Restart, entity identity, confirmed statistics and rejected preparation: PASS"
        )

        assert await hass.config_entries.async_unload(entry_id)
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.NOT_LOADED
        assert entry_id not in hass.data.get(DOMAIN, {})
        assert await hass.config_entries.async_setup(entry_id)
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        assert sensor_state(hass, entry_id, UNIQUE_ID_WASH_TOTAL_CYCLES).state == "51"
        LOGGER.info("Unload, setup again and preserved counter: PASS")
        await reconfigure(hass, entry)
        entries = er.async_entries_for_config_entry(er.async_get(hass), entry_id)
        after_reconfigure = {item.unique_id: item.entity_id for item in entries}
        assert all(
            after_reconfigure.get(key) == value
            for key, value in registry_snapshot.items()
        )
        LOGGER.info("Reconfigure, local reload and retain existing IDs: PASS")
        await delayed_test(hass, entry, washer)

    finally:
        await hass.async_stop()


async def main() -> None:
    assert __version__ == "2026.12.3", __version__
    LOGGER.info("Home Assistant %s", __version__)
    washer = Washer()
    app = web.Application()
    app.router.add_get("/{endpoint}", washer.reply)
    runner = web.AppRunner(app, access_log=None)
    write_url = client._write_url
    await runner.setup()
    try:
        site = web.TCPSite(runner, "127.0.0.1", 8765)
        await site.start()
        # With Docker's network disabled there are no multicast interfaces.
        # Keep HA's HTTP session and the Candy transport; use a loopback resolver.
        with (
            patch.object(
                client,
                "_write_url",
                lambda device_ip, use_encryption, data: write_url(
                    "127.0.0.1:8765", use_encryption, data
                ),
            ),
            patch.object(
                client,
                "_status_url",
                lambda *_: "http://127.0.0.1:8765/http-read.json?encrypted=1",
            ),
            patch.object(
                client,
                "_statistics_url",
                lambda *_: "http://127.0.0.1:8765/http-getStatistics.json?encrypted=1",
            ),
            patch.object(
                client,
                "_prepare_statistics_url",
                lambda *_: (
                    "http://127.0.0.1:8765/http-prepareStatistics.json?encrypted=1"
                ),
            ),
            patch(
                "homeassistant.helpers.aiohttp_client._async_make_resolver",
                side_effect=lambda hass: LoopbackResolver(),
            ),
            tempfile.TemporaryDirectory(prefix="vz-candy-ha-") as config_dir,
        ):
            components = Path(config_dir, "custom_components")
            components.mkdir()
            shutil.copytree(COMPONENT, components / DOMAIN)
            entry_id, registry_snapshot = await first_boot(
                config_dir, "192.168.10.70", washer
            )
            await second_boot(config_dir, entry_id, registry_snapshot, washer)
            assert washer.calls["/http-write.json"] == 2
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    LOGGER.setLevel(logging.INFO)
    asyncio.run(main())
