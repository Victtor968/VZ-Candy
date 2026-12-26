"""Restoring totals may log the event, never the household's IDs or counts."""

import json
import logging

from homeassistant.components.sensor import SensorExtraStoredData
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_IP_ADDRESS, CONF_PASSWORD
from homeassistant.core import State
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    mock_restore_cache_with_extra_data,
)

from custom_components.vz_candy import const as c
from custom_components.vz_candy.client.model import WashingMachineStatistics
from custom_components.vz_candy.diagnostics import async_get_config_entry_diagnostics
from custom_components.vz_candy.helpers import restore_last_known_statistics

from .common import TEST_IP
from .test_review_findings import _CBDO, _PREPARE_URL, _STATUS_URL, _status

_DOMAIN_LOG = "custom_components.vz_candy"
_WASH = "sensor.private_laundry_wash"
_DRY = "sensor.private_laundry_dry"
_COUNTS = (81237, 45256, 22104, 23152)


def _register(hass):
    entry = MockConfigEntry(
        domain=c.DOMAIN,
        data={
            **_CBDO,
            CONF_IP_ADDRESS: TEST_IP,
            CONF_PASSWORD: "",
            c.CONF_KEY_USE_ENCRYPTION: False,
            c.CONF_KEY_MODE: c.MODE_READ_ONLY,
        },
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    for template, entity_id in (
        (c.UNIQUE_ID_WASH_TOTAL_CYCLES, _WASH),
        (c.UNIQUE_ID_WASH_DRY_TOTAL_CYCLES, _DRY),
    ):
        sensor = registry.async_get_or_create(
            "sensor", c.DOMAIN, template.format(entry.entry_id), config_entry=entry
        )
        registry.async_update_entity(sensor.entity_id, new_entity_id=entity_id)
    return entry


def _check_restore_events(caplog, expected):
    records = [
        record for record in caplog.records if record.name == _DOMAIN_LOG + ".helpers"
    ]
    # A muted logger would also hide private data. Require the actual events.
    assert len(records) == expected
    for record in records:
        assert record.levelno == logging.DEBUG
        assert not record.args and record.exc_info is None
        text = record.getMessage()
        assert "private_laundry" not in text and "sensor." not in text
        assert not any(char.isdecimal() for char in text)
    assert len({record.getMessage() for record in records}) == expected


@pytest.mark.parametrize(
    ("wash", "dry", "expected"),
    [
        ("81237", "unknown", WashingMachineStatistics(81237, None, None, None)),
        ("unavailable", "45256", WashingMachineStatistics(None, 45256, 22104, 23152)),
        ("0", "0", WashingMachineStatistics(0, 0, None, None)),
        ("81237", "45256", WashingMachineStatistics(*_COUNTS)),
        ("unknown", "unavailable", None),
    ],
    ids=["washing", "drying", "zero_inconsistent_parts", "both", "absent"],
)
async def test_live_counter_restore_is_private(hass, caplog, wash, dry, expected):
    """Keep legitimate zeroes and partial totals without disclosing any values."""
    entry = _register(hass)
    hass.states.async_set(_WASH, wash)
    hass.states.async_set(
        _DRY, dry, {"cotton_cycles": 22104, "synthetic_cycles": 23152}
    )
    with caplog.at_level(logging.DEBUG, logger=_DOMAIN_LOG):
        assert restore_last_known_statistics(hass, entry.entry_id) == expected
    _check_restore_events(caplog, int(wash.isdecimal()) + int(dry.isdecimal()))


@pytest.mark.parametrize("late", [False, True], ids=["cache", "native_after_rejection"])
async def test_counter_restore_during_entry_setup(hass, aioclient_mock, caplog, late):
    """Exercise both restore passes through HA, including rejected statistics."""
    entry = _register(hass)
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State(entity_id, "unknown" if late else str(total)),
                SensorExtraStoredData(
                    native_value=total, native_unit_of_measurement=None
                ).as_dict(),
            )
            for entity_id, total in ((_WASH, _COUNTS[0]), (_DRY, _COUNTS[1]))
        ],
    )
    aioclient_mock.get(_STATUS_URL, json=_status(1))
    aioclient_mock.get(_PREPARE_URL, json={"response": "ERROR"})
    with caplog.at_level(logging.DEBUG, logger=_DOMAIN_LOG):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        before = len(aioclient_mock.mock_calls)
        diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert len(aioclient_mock.mock_calls) == before
    paths = [call[1].path for call in aioclient_mock.mock_calls]
    assert paths == ["/http-read.json"] + (
        ["/http-prepareStatistics.json"] if late else []
    )
    stats = hass.data[c.DOMAIN][entry.entry_id][c.DATA_KEY_STATS_COORDINATOR]
    assert stats.statistics_stale and stats.statistics_prepare_rejected is late
    assert diagnostics["statistics_prepare_rejected"] is late
    assert stats.data == WashingMachineStatistics(*_COUNTS[:2], None, None)
    for entity_id, total in ((_WASH, _COUNTS[0]), (_DRY, _COUNTS[1])):
        state = hass.states.get(entity_id)
        assert state.state == str(total)
        assert state.attributes["statistics_status"] == (
            "firmware_rejected_cached" if late else "cached"
        )
    payload = json.dumps(diagnostics)
    assert "private_laundry" not in payload
    assert all(str(total) not in payload for total in _COUNTS)
    _check_restore_events(caplog, 2)
