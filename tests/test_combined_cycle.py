"""Follow a simulated delayed start through the UI schema, HA services and transport."""

from datetime import UTC, datetime, timedelta
import json

import pytest

from custom_components.vz_candy import const as c
from custom_components.vz_candy.client.codec import _xor_encrypt
from custom_components.vz_candy.diagnostics import async_get_config_entry_diagnostics

from .common import TEST_IP
from .test_remote_button_guards import _writes
from .test_review_findings import _WRITE_URL, _get_state
from .test_setup import _CATALOG, _FORM, _KEY, configure, stub
from .test_write_entities_washing_machine import _IDLE_JSON


@pytest.mark.parametrize(
    ("label", "target", "duration"),
    [("extra_dry", 1, 219), ("cupboard_dry", 2, 199), ("iron_dry", 3, 129)],
)
async def test_combined_delayed_roundtrip(
    hass, aioclient_mock, freezer, label, target, duration
):
    freezer.move_to("2026-12-23T12:56:00+00:00")
    stub(aioclient_mock)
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
    catalog = {**_CATALOG, c.CONF_KEY_PROGRAMS: [recipe]}
    result = await configure(
        hass, dict(_FORM, control=True, catalog=json.dumps(catalog))
    )
    assert result["type"] == "create_entry"
    entry = result["result"]
    await hass.async_block_till_done()
    assert entry.unique_id == c.DOMAIN
    coord = hass.data[c.DOMAIN][entry.entry_id][c.DATA_KEY_COORDINATOR]

    def state(platform, uid):
        return _get_state(hass, platform, uid, entry.entry_id)

    async def service(platform, name, uid, **kw):
        await hass.services.async_call(
            platform,
            name,
            {"entity_id": state(platform, uid).entity_id, **kw},
            blocking=True,
        )
        await hass.async_block_till_done()

    def response(**kw):
        aioclient_mock.clear_requests()
        body = json.loads(_IDLE_JSON)
        body["statusLavatrice"].update(kw)
        aioclient_mock.get(
            _WRITE_URL, text=_xor_encrypt('{"response":"SUCCESS"}', _KEY)
        )
        aioclient_mock.get(
            "http://" + TEST_IP + "/http-read.json?encrypted=1",
            text=_xor_encrypt(json.dumps(body), _KEY),
        )

    for k, v in [
        (c.UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT, "wash_and_dry"),
        (c.UNIQUE_ID_WASH_DRY_SELECT, label),
        (c.UNIQUE_ID_WASH_TEMP_SELECT, "30"),
        (c.UNIQUE_ID_WASH_SPIN_SELECT, "1200"),
    ]:
        await service("select", "select_option", k, option=v)
    await service("number", "set_value", c.UNIQUE_ID_WASH_DELAY_NUMBER, value=120)
    assert not _writes(aioclient_mock)
    response(
        MachMd="5",
        DelVal="2",
        DryT=str(target),
        RemTime=str(duration),
        Temp="30",
        SpinSp="12",
    )
    await service("button", "press", c.UNIQUE_ID_WASH_START_BUTTON)
    (start,) = _writes(aioclient_mock)
    query = f"Write=1&Pa=0&Sel=0&PrNm=1&DelMd=1&DelVl=2&TmpTgt=30&TmpDf=40&SpdTgt=12&SpdDef=8&Stm=0&Dry={target}&RecipeId=0&CheckUpState=0"
    assert dict(start[1].query) == {"encrypted": "1", "data": _xor_encrypt(query, _KEY)}
    await coord.async_refresh()
    initial = datetime.now(UTC) + timedelta(hours=2)
    assert coord.wash_scheduled_start == initial
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert (diag["DryT"], diag["RemTime"], diag["delay_minutes"]) == (
        target,
        duration,
        120,
    )
    assert state("sensor", c.UNIQUE_ID_WASH_DELAY).state == "120"
    assert state("sensor", c.UNIQUE_ID_WASH_DRY_TARGET).state == label
    freezer.tick(timedelta(minutes=2))
    await coord.async_refresh()
    assert coord.wash_scheduled_start == initial
    assert len(_writes(aioclient_mock)) == 1
    response(DelVal="255", DryT="0")
    await service("button", "press", c.UNIQUE_ID_WASH_STOP_BUTTON)
    (cancel,) = _writes(aioclient_mock)
    assert dict(cancel[1].query) == {
        "encrypted": "1",
        "data": _xor_encrypt("Write=1&StSt=0&DelMd=0&PrNm=1", _KEY),
    }
    await coord.async_refresh()
    assert coord.wash_scheduled_start is None
    assert state("sensor", c.UNIQUE_ID_WASH_DELAY).state == "0"
    assert float(state("number", c.UNIQUE_ID_WASH_DELAY_NUMBER).state) == 120
    assert state("button", c.UNIQUE_ID_WASH_STOP_BUTTON).state == "unavailable"
    assert len(_writes(aioclient_mock)) == 1
