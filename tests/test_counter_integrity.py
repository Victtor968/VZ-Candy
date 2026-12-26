"""Simulate contradictory statistics replies and independent HA restore sources."""

from homeassistant.components.sensor import SensorExtraStoredData
from homeassistant.const import MAX_LENGTH_STATE_STATE
from homeassistant.core import State
import pytest
from pytest_homeassistant.common import mock_restore_cache_with_extra_data

from custom_components.vz_candy import const as c
from custom_components.vz_candy.client.model import WashingMachineStatistics
from custom_components.vz_candy.diagnostics import async_get_config_entry_diagnostics

from .test_a8_restore_privacy import _DRY, _WASH, _register
from .test_firmware import machine
from .test_remote_button_guards import _writes
from .test_review_findings import (
    _PREPARE_URL,
    _STATISTICS_URL,
    _STATUS_URL,
    _get_state,
    _status,
)

_TOTALS = (_WASH, _DRY)
_CONFIRMED = WashingMachineStatistics(400, 13, 4, 9)


def _sample(wash=400, cotton=4, synthetic=9, **fields):
    return {
        "statusCounters": {
            "Temp40": wash,
            "DryCotton60": cotton,
            "DrySynt60": synthetic,
        },
        **fields,
    }


async def _refresh(http, stats, payload, *, prepare="SUCCESS", code=200):
    http.clear_requests()
    http.get(_PREPARE_URL, json={"response": prepare})
    http.get(_STATISTICS_URL, json=payload, status=code)
    await stats.async_request_refresh()
    expected = ["/http-prepareStatistics.json"]
    if prepare == "SUCCESS":
        expected.append("/http-getStatistics.json")
    assert [url.path for _, url, *_ in http.mock_calls] == expected
    assert not _writes(http)


def _assert_totals(hass, entry, wash, dry, status):
    for template, value in (
        (c.UNIQUE_ID_WASH_TOTAL_CYCLES, wash),
        (c.UNIQUE_ID_WASH_DRY_TOTAL_CYCLES, dry),
    ):
        sensor = _get_state(hass, "sensor", template, entry.entry_id)
        assert sensor.state == str(value)
        assert sensor.attributes.get("statistics_status") == status


@pytest.mark.parametrize(
    "reply",
    ["ERROR", "NO GET", " error ", "\x00No Get\r\n", "UNKNOWN", None, False, [], {}],
)
async def test_failed_reply_cannot_raise_counter_floor(hass, aioclient_mock, reply):
    entry, data, status, stats = await machine(hass, aioclient_mock)
    await _refresh(aioclient_mock, stats, _sample())
    _assert_totals(hass, entry, 400, 13, None)
    await _refresh(aioclient_mock, stats, _sample(500, 7, 11, response=reply))
    _assert_totals(hass, entry, 400, 13, "cached")
    assert stats.data == _CONFIRMED
    assert stats.statistics_stale and not stats.statistics_prepare_rejected
    assert not status.status_confirmed and not status.statistics_pending
    assert data[c.DATA_KEY_WRITE_PENDING] == 0
    await _refresh(aioclient_mock, stats, _sample(401, 5))
    _assert_totals(hass, entry, 401, 14, None)
    assert not status.status_confirmed


@pytest.mark.parametrize("reply", ["OK", "SUCCESS", " success\x00 ", "\tok\n"])
async def test_positive_counter_envelope_is_accepted(hass, aioclient_mock, reply):
    entry, _, _, stats = await machine(hass, aioclient_mock)
    await _refresh(aioclient_mock, stats, _sample(response=reply))
    _assert_totals(hass, entry, 400, 13, None)
    assert stats.data == _CONFIRMED
    assert not stats.statistics_stale


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        (_sample(500, 7), 503),
        (_sample(500, 7, response="ERROR"), 200),
        (_sample(500, "bad"), 200),
        (_sample("9" * (MAX_LENGTH_STATE_STATE + 1)), 200),
        (_sample(500, "9" * MAX_LENGTH_STATE_STATE), 200),
    ],
    ids=["http", "refused_read", "bad_counter", "oversize_wash", "dry_sum_overflow"],
)
async def test_successful_prepare_followed_by_invalid_get(
    hass, aioclient_mock, payload, code
):
    entry, _, _, stats = await machine(hass, aioclient_mock)
    await _refresh(aioclient_mock, stats, _sample())
    await _refresh(aioclient_mock, stats, _sample(), prepare="ERROR")
    _assert_totals(hass, entry, 400, 13, "firmware_rejected_cached")
    assert stats.statistics_prepare_rejected
    await _refresh(aioclient_mock, stats, payload, code=code)
    _assert_totals(hass, entry, 400, 13, "cached")
    assert stats.data == _CONFIRMED
    diagnostic = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostic["statistics_prepare_rejected"] is False
    await _refresh(aioclient_mock, stats, _sample(401, 5))
    _assert_totals(hass, entry, 401, 14, None)


def _stored(uid, displayed, native, **attributes):
    return (
        State(uid, displayed, attributes),
        SensorExtraStoredData(
            native_value=native, native_unit_of_measurement=None
        ).as_dict(),
    )


async def _restore(hass, http, stored, *, first=None, mode=1):
    entry = _register(hass)
    mock_restore_cache_with_extra_data(hass, stored)
    http.get(_STATUS_URL, json=_status(mode))
    http.get(_PREPARE_URL, text="SUCCESS" if first else "ERROR")
    if first:
        http.get(_STATISTICS_URL, json=first)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert not _writes(http)
    return entry, hass.data[c.DOMAIN][entry.entry_id][c.DATA_KEY_STATS_COORDINATOR]


@pytest.mark.parametrize("native_wash", [False, True])
@pytest.mark.parametrize("native_dry", [False, True])
async def test_independent_sources_survive_regressions_and_recover(
    hass, aioclient_mock, native_wash, native_dry
):
    entry, stats = await _restore(
        hass,
        aioclient_mock,
        [
            _stored(_WASH, "unknown" if native_wash else "400", 400),
            _stored(
                _DRY,
                "unavailable" if native_dry else "13",
                13,
                cotton_cycles=4,
                synthetic_cycles=9,
            ),
        ],
    )
    native_only = native_wash and native_dry
    assert len(aioclient_mock.mock_calls) == (2 if native_only else 1)
    _assert_totals(
        hass, entry, 400, 13, "firmware_rejected_cached" if native_only else "cached"
    )
    assert stats.data == _CONFIRMED
    for sample in (_sample(399), _sample(400, 3), _sample(401, 3, 11)):
        await _refresh(aioclient_mock, stats, sample)
        _assert_totals(hass, entry, 400, 13, "cached")
        assert stats.data == _CONFIRMED
    await _refresh(aioclient_mock, stats, _sample(401, 5))
    _assert_totals(hass, entry, 401, 14, None)


@pytest.mark.parametrize(
    ("first", "wash", "dry", "status"),
    [
        (_sample(399, 5), 400, 13, "cached"),
        (_sample(401, 3), 400, 13, "cached"),
        (_sample(401, 5), 401, 14, None),
        ({"statusCounters": {"Temp40": 401}}, 400, 13, "cached"),
    ],
)
async def test_native_restore_protects_first_live_read(
    hass, aioclient_mock, first, wash, dry, status
):
    entry, stats = await _restore(
        hass,
        aioclient_mock,
        [_stored(_WASH, "unknown", 400), _stored(_DRY, "unavailable", 13)],
        first=first,
    )
    assert len(aioclient_mock.mock_calls) == 3
    _assert_totals(hass, entry, wash, dry, status)
    assert (stats.data.total_cycles, stats.data.total_drying_cycles) == (wash, dry)
    await _refresh(aioclient_mock, stats, _sample(), prepare="NO GET")
    _assert_totals(hass, entry, wash, dry, "firmware_rejected_cached")


@pytest.mark.parametrize(
    "invalid", [-1, "-2", "3_9", "٤", True, 4.5, "9" * (MAX_LENGTH_STATE_STATE + 1)]
)
async def test_invalid_native_values_do_not_become_confirmed(
    hass, aioclient_mock, invalid
):
    entry, stats = await _restore(
        hass,
        aioclient_mock,
        [_stored(uid, "unknown", invalid) for uid in _TOTALS],
    )
    _assert_totals(hass, entry, "unknown", "unknown", "firmware_rejected")
    assert stats.data is None
    await _refresh(aioclient_mock, stats, _sample(0, 0, 0))
    _assert_totals(hass, entry, 0, 0, None)


async def test_native_zero_and_missing_component(hass, aioclient_mock):
    entry, stats = await _restore(
        hass,
        aioclient_mock,
        [_stored(_WASH, "unknown", 0), _stored(_DRY, "0", 0, cotton_cycles="9" * 5000)],
    )
    _assert_totals(hass, entry, 0, 0, "cached")
    assert stats.data == WashingMachineStatistics(0, 0, None, None)


async def test_offline_native_restore_is_cached_without_http(hass, aioclient_mock):
    entry, stats = await _restore(
        hass,
        aioclient_mock,
        [_stored(_WASH, "unknown", 400), _stored(_DRY, "unavailable", 13)],
        mode=0,
    )
    await stats.async_request_refresh()
    _assert_totals(hass, entry, 400, 13, "cached")
    assert [url.path for _, url, *_ in aioclient_mock.mock_calls] == ["/http-read.json"]
    assert stats.data == WashingMachineStatistics(400, 13, None, None)


@pytest.mark.parametrize(
    "metadata",
    [
        {"native_value": 400},
        {"native_value": 400, "native_unit_of_measurement": "min"},
    ],
)
async def test_only_unitless_sensor_metadata_is_a_counter(
    hass, aioclient_mock, metadata
):
    entry, stats = await _restore(
        hass, aioclient_mock, [(State(uid, "unknown"), metadata) for uid in _TOTALS]
    )
    _assert_totals(hass, entry, "unknown", "unknown", "firmware_rejected")
    assert stats.data is None


async def test_rejected_initial_get_never_seeds_totals(hass, aioclient_mock):
    entry, stats = await _restore(
        hass, aioclient_mock, [], first=_sample(500, 7, response="ERROR")
    )
    assert not stats.last_update_success and stats.data is None
    assert not stats.statistics_prepare_rejected and stats.statistics_stale
    await _refresh(aioclient_mock, stats, _sample())
    _assert_totals(hass, entry, 400, 13, None)
    assert stats.data == _CONFIRMED
