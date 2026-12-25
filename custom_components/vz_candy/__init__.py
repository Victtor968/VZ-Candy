"""The Candy integration."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import timedelta
import logging
from time import monotonic
from typing import Any

import aiohttp
from homeassistant.components.persistent_notification import (
    async_create as pn_async_create,
    async_dismiss as pn_async_dismiss,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_IP_ADDRESS, CONF_PASSWORD
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import CandyClient, CandyStatisticsPrepareRejected, CandyStatusNotReady
from .client.model import (
    MachineState,
    WashingMachineStatistics,
    WashingMachineStatus,
    WashProgramState,
)
from .compatibility import MINIMUM_HA, supported_core
from .const import (
    CONF_KEY_INTERFACE_TYPE,
    CONF_KEY_MODE,
    CONF_KEY_PROGRAM_LANGUAGE,
    CONF_KEY_USE_ENCRYPTION,
    DATA_KEY_CLIENT,
    DATA_KEY_COORDINATOR,
    DATA_KEY_STATS_COORDINATOR,
    DATA_KEY_STATS_REFRESH_UNSUB,
    DATA_KEY_WASH_ERROR_UNSUB,
    DATA_KEY_WRITE_PENDING,
    DOMAIN,
    MODE_FULL_CONTROL,
    NOTIF_ID_WASH_ERROR,
    PLATFORMS,
    UNIQUE_ID_WASHER_DRYER,
)
from .helpers import (
    get_appliance_error_notification_strings,
    restore_last_known_statistics as _restore_last_known_statistics,
)
from .model_profiles import uses_cbdo_profile, washer_model_profile
from .provisioning import validate_entry
from .schedule import remember_start, restore_start
from .statistics import CandyWashingStatisticsCoordinator
from .status_coordinator import (
    STATUS_CACHE_MAX_AGE,
    CandyStatusCoordinator as CBDOCoordinator,
    StartInterlock,
)

_LOGGER = logging.getLogger(__name__)

# Machine states that strongly suggest the user powered off the device intentionally.
# In these cases, a timeout is treated as "Off" rather than "unavailable".
_OFF_INFERRED_STATES = {
    MachineState.FINISHED,
    MachineState.FINISHED1,
    MachineState.FINISHED2,
    MachineState.IDLE,
    MachineState.DELAYED_START_SELECTION,
}

# Poll fast while the machine is unreachable (synthetic OFF) so wakeup is detected quickly.
SCAN_INTERVAL_ACTIVE = timedelta(seconds=60)
SCAN_INTERVAL_RESTING = timedelta(seconds=20)
MAX_CONSECUTIVE_TIMEOUTS = 3


def _make_off_status(last: WashingMachineStatus) -> WashingMachineStatus:
    return _offline_washing_machine()


def _restore_last_known_status(
    hass: HomeAssistant, config_entry_id: str
) -> WashingMachineStatus | None:
    registry = er.async_get(hass)
    if registry.async_get_entity_id(
        "sensor", DOMAIN, UNIQUE_ID_WASHER_DRYER.format(config_entry_id)
    ):
        return _offline_washing_machine()
    return None


def _offline_washing_machine() -> WashingMachineStatus:
    """Minimal WashingMachineStatus for an offline device (shows Off in sensors)."""
    return WashingMachineStatus(
        machine_state=MachineState.OFF,
        program_state=WashProgramState.STOPPED,
        program=0,
        program_code=None,
        temp=0,
        spin_speed=0,
        remaining_minutes=0,
        remote_control=False,
        fill_percent=None,
        error=None,
        delay_value=None,
        ntc_water=None,
        ntc_drum=None,
        motor_speed_freq=None,
        motor_state=None,
        unbalance_fault=None,
        unbalance_count=None,
        fault_count=None,
        dis_test_res=None,
        checkup_state=None,
        soil_level=None,
        recipe_id=None,
        dry_target=None,
    )


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Set up Candy from a config entry."""
    if not supported_core():
        raise ConfigEntryError(
            f"VZ Candy requires Home Assistant {MINIMUM_HA} or later"
        )

    try:
        validate_entry(hass, config_entry.data)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ConfigEntryError("Invalid or conflicting CBDO configuration") from exc
    ip_address = config_entry.data[CONF_IP_ADDRESS]
    encryption_key = config_entry.data.get(CONF_PASSWORD, "")
    use_encryption = config_entry.data.get(CONF_KEY_USE_ENCRYPTION, True)
    interface_type = config_entry.data.get(CONF_KEY_INTERFACE_TYPE, "")

    session = async_get_clientsession(hass)
    profile = washer_model_profile(config_entry.data)
    cbdo = uses_cbdo_profile(config_entry.data)
    client = CandyClient(
        session,
        ip_address,
        encryption_key,
        use_encryption,
        profile.interface_type or interface_type,
        cbdo=cbdo,
        write_enabled=config_entry.data.get(CONF_KEY_MODE) == MODE_FULL_CONTROL,
        remaining_time_in_minutes=profile.remaining_time_in_minutes,
        delay_in_hours=profile.delay_in_hours,
        idle_delay_sentinel=profile.idle_delay_sentinel,
        strict_legacy_statistics_prepare=profile.strict_legacy_statistics_prepare,
    )

    # A registered entity identifies the appliance type even before it responds.
    # Use an unconfirmed offline status so an existing entry can load without it.
    last_known_status = _restore_last_known_status(hass, config_entry.entry_id)
    if last_known_status is not None:
        _LOGGER.debug(
            "Pre-populated last_known_status from HA state machine: %s",
            type(last_known_status).__name__,
        )

    consecutive_timeouts = 0
    first_no_get: float | None = None

    async def update_status():
        nonlocal last_known_status, consecutive_timeouts, first_no_get
        # Inhibit coordinator poll while write operation or post-command settling delay is active
        entry_data_dict = hass.data.get(DOMAIN, {}).get(config_entry.entry_id, {})
        if entry_data_dict.get(DATA_KEY_WRITE_PENDING, 0) > 0 and (
            cbdo or last_known_status is not None
        ):
            _LOGGER.debug(
                "Skipping coordinator poll for %s: write operation pending", DOMAIN
            )
            if isinstance(coordinator, CBDOCoordinator):
                coordinator.defer_status_poll()
            if last_known_status is not None:
                return last_known_status
            raise UpdateFailed("Status read deferred: appliance command pending")

        prev_state = getattr(last_known_status, "machine_state", None)
        is_already_off = prev_state == MachineState.OFF
        can_infer_off = prev_state in _OFF_INFERRED_STATES or is_already_off
        # When we can fall back to Off, use a short timeout — this cuts the stall caused by
        # the OS TCP retransmit cycle (~13s) for offline devices. 7s is chosen to guarantee
        # the rate limiter (max_rate=1, time_period=3s) clears before the HTTP request starts,
        # plus margin for WiFi jitter and slow firmware. Live devices respond in <100ms.
        poll_timeout = 7 if can_infer_off else 40
        try:
            # Use a single attempt (no backoff) when we can fall back to a cached Off status —
            # retrying a connection error against an offline device just wastes time at startup.
            fetch = client.status() if can_infer_off else client.status_with_retry()
            async with asyncio.timeout(poll_timeout):
                status = await fetch
                if isinstance(coordinator, CBDOCoordinator):
                    coordinator.confirm_status_read(status)
                _LOGGER.debug("Fetched appliance status (%s)", type(status).__name__)
                last_known_status = status
                consecutive_timeouts = 0
                first_no_get = None
                coordinator.update_interval = SCAN_INTERVAL_ACTIVE
                if (
                    profile.active_poll_interval is not None
                    and isinstance(status, WashingMachineStatus)
                    and status.machine_state
                    in {
                        MachineState.RUNNING,
                        MachineState.PAUSED,
                        MachineState.DELAYED_START_SELECTION,
                        MachineState.DELAYED_START_PROGRAMMED,
                    }
                ):
                    coordinator.update_interval = profile.active_poll_interval
                return status
        except CandyStatusNotReady as err:
            coordinator.status_confirmed = False
            # A reply proves that the appliance is reachable, not that it is
            # off or that the cached telemetry is current.
            consecutive_timeouts = 0
            now = monotonic()
            if first_no_get is None:
                first_no_get = now
            age = coordinator.status_age
            if age is None:
                # A restored offline status has no confirmed read timestamp.
                age = now - first_no_get
            if last_known_status is not None and age < STATUS_CACHE_MAX_AGE:
                return last_known_status
            last_known_status = None
            raise UpdateFailed(str(err)) from err
        except (TimeoutError, aiohttp.ClientError) as err:
            if isinstance(coordinator, CBDOCoordinator):
                coordinator.status_confirmed = False
            consecutive_timeouts += 1
            resting_interval = SCAN_INTERVAL_RESTING
            # is_already_off and can_infer_off are only True when
            # last_known_status is not None; the explicit check is for the type checker.
            if is_already_off and last_known_status is not None:
                coordinator.update_interval = resting_interval
                last_known_status = _make_off_status(last_known_status)
                return last_known_status

            if (
                prev_state == MachineState.DELAYED_START_PROGRAMMED
                and last_known_status is not None
            ):
                # A transient dropout does not cancel a scheduled wash. After three
                # misses report unavailable instead of assuming it was turned off.
                if consecutive_timeouts < MAX_CONSECUTIVE_TIMEOUTS:
                    return last_known_status
                raise UpdateFailed("Unconfirmed delayed start") from err
            if can_infer_off and last_known_status is not None:
                if consecutive_timeouts < MAX_CONSECUTIVE_TIMEOUTS:
                    _LOGGER.debug(
                        "Device at %s is unreachable (attempt %d/%d, last state: %s). "
                        "Retrying in %s.",
                        DOMAIN,
                        consecutive_timeouts,
                        MAX_CONSECUTIVE_TIMEOUTS,
                        prev_state,
                        resting_interval,
                    )
                    coordinator.update_interval = resting_interval
                    return last_known_status

                _LOGGER.debug(
                    "Device at %s is unreachable after %d attempts (last state: %s). "
                    "Assuming it was powered off.",
                    DOMAIN,
                    consecutive_timeouts,
                    prev_state,
                )
                coordinator.update_interval = resting_interval
                last_known_status = _make_off_status(last_known_status)
                return last_known_status
            raise UpdateFailed(
                f"Error communicating with API: {type(err).__name__}"
            ) from err
        except Exception as err:
            if isinstance(coordinator, CBDOCoordinator):
                coordinator.status_confirmed = False
            raise UpdateFailed(
                f"Error communicating with API: {type(err).__name__}"
            ) from err

    coordinator = CBDOCoordinator(
        hass,
        _LOGGER,
        name=DOMAIN,
        update_interval=SCAN_INTERVAL_ACTIVE,
        update_method=update_status,
        client=client,
    )

    # Retain only the safety latch across entry reloads, never cached permission.
    coordinator.start_interlock = hass.data.setdefault(
        f"{DOMAIN}_start_interlock_{config_entry.entry_id}", StartInterlock()
    )
    await coordinator.async_config_entry_first_refresh()
    if isinstance(coordinator, CBDOCoordinator):
        restore_start(hass, config_entry.entry_id, coordinator)

    hass.data.setdefault(DOMAIN, {})[config_entry.entry_id] = {
        DATA_KEY_COORDINATOR: coordinator,
        DATA_KEY_CLIENT: client,
    }

    @callback
    def clean_failed_setup() -> None:
        _remove_entry_runtime(hass, config_entry.entry_id)

    config_entry.async_on_unload(clean_failed_setup)

    if isinstance(coordinator.data, WashingMachineStatus):
        last_known_statistics = _restore_last_known_statistics(
            hass, config_entry.entry_id
        )

        async def update_statistics() -> WashingMachineStatistics | None:
            nonlocal last_known_statistics
            entry_data_dict = hass.data.get(DOMAIN, {}).get(config_entry.entry_id, {})
            if entry_data_dict.get(DATA_KEY_WRITE_PENDING, 0) > 0 and (
                cbdo or last_known_statistics is not None
            ):
                _LOGGER.debug("Skipping statistics poll: write operation pending")
                if last_known_statistics is not None:
                    return last_known_statistics
                raise UpdateFailed("Statistics deferred: appliance command pending")
            if getattr(coordinator.data, "machine_state", None) == MachineState.OFF:
                if last_known_statistics is not None:
                    return last_known_statistics
                # Being off without a cached counter is an expected state.
                # Keep the value unknown until the appliance can provide statistics.
                return None

            domain_data = hass.data.setdefault(DOMAIN, {}).setdefault(
                config_entry.entry_id, {}
            )
            domain_data[DATA_KEY_WRITE_PENDING] = (
                domain_data.get(DATA_KEY_WRITE_PENDING, 0) + 1
            )
            if isinstance(coordinator, CBDOCoordinator):
                coordinator.statistics_pending = True
                coordinator.async_update_listeners()
            stats_coordinator.partial_read = False
            try:
                async with asyncio.timeout(40):
                    stats = await client.statistics_with_retry()

                    previous = last_known_statistics or stats_coordinator.data
                    if previous is not None and stats.regresses(previous):
                        stats_coordinator.statistics_stale = True
                        return previous
                    stats_coordinator.statistics_prepare_rejected = False
                    stats_coordinator.statistics_stale = (
                        stats.total_drying_cycles is None
                    )
                    stats_coordinator.partial_read = stats.total_drying_cycles is None
                    last_known_statistics = stats
                    return stats
            except CandyStatisticsPrepareRejected:
                # A firmware response is not a transport failure or a new counter.
                if not stats_coordinator.statistics_prepare_rejected:
                    _LOGGER.info(
                        "Appliance rejected statistics preparation; preserving any confirmed counters"
                    )
                stats_coordinator.statistics_prepare_rejected = True
                stats_coordinator.statistics_stale = True
                return last_known_statistics
            except (
                aiohttp.ClientError,
                TimeoutError,
                ValueError,
                TypeError,
                KeyError,
            ) as err:
                stats_coordinator.statistics_stale = True
                if isinstance(coordinator, CBDOCoordinator):
                    coordinator.status_confirmed = False
                if last_known_statistics is not None:
                    _LOGGER.warning(
                        "Failed to fetch statistics (%s); returning last known value.",
                        type(err).__name__,
                    )
                    return last_known_statistics
                raise UpdateFailed(
                    f"Error fetching statistics: {type(err).__name__}"
                ) from err
            finally:
                domain_data[DATA_KEY_WRITE_PENDING] -= 1
                if isinstance(coordinator, CBDOCoordinator):
                    coordinator.statistics_pending = False
                    coordinator.async_update_listeners()

        stats_coordinator = CandyWashingStatisticsCoordinator(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_statistics",
            update_interval=timedelta(hours=1),
            update_method=update_statistics,
        )
        machine_is_off = (
            getattr(coordinator.data, "machine_state", None) == MachineState.OFF
        )
        if last_known_statistics is not None:
            # Seed the coordinator with the restored value so we skip the initial
            # network fetch (which would retry 3× against an offline machine).
            stats_coordinator.statistics_stale = True
            stats_coordinator.async_set_updated_data(last_known_statistics)
        elif machine_is_off:
            # Device is off — total_cycles cannot have changed, skip the fetch.
            # The hourly poll will retrieve it once the device is reachable.
            pass
        else:
            await stats_coordinator.async_refresh()
        hass.data[DOMAIN][config_entry.entry_id][DATA_KEY_STATS_COORDINATOR] = (
            stats_coordinator
        )
        unsub_stats_refresh = _register_stats_refresh_listener(
            hass, config_entry, coordinator, stats_coordinator
        )
        hass.data[DOMAIN][config_entry.entry_id][DATA_KEY_STATS_REFRESH_UNSUB] = (
            unsub_stats_refresh
        )

        unsub_wash_error = _register_wash_error_listener(
            hass, config_entry, coordinator
        )
        hass.data[DOMAIN][config_entry.entry_id][DATA_KEY_WASH_ERROR_UNSUB] = (
            unsub_wash_error
        )

    await hass.config_entries.async_forward_entry_setups(config_entry, PLATFORMS)

    if isinstance(coordinator.data, WashingMachineStatus):
        stats_coord = (
            hass.data.get(DOMAIN, {})
            .get(config_entry.entry_id, {})
            .get(DATA_KEY_STATS_COORDINATOR)
        )
        if stats_coord is not None and stats_coord.data is None:
            restored = _restore_last_known_statistics(hass, config_entry.entry_id)
            if restored is not None:
                last_known_statistics = restored
                stats_coord.statistics_stale = True
                stats_coord.async_set_updated_data(restored)

    return True


_FINISHED_STATES = {MachineState.FINISHED1, MachineState.FINISHED2}


def _register_stats_refresh_listener(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    coordinator: DataUpdateCoordinator[Any],
    stats_coordinator: DataUpdateCoordinator[Any],
) -> Callable[[], None]:
    """Refresh after a cycle finishes or an offline device wakes without statistics."""
    initial = coordinator.data
    prev_state: list[MachineState | None] = [
        getattr(initial, "machine_state", None) if initial is not None else None
    ]

    def _on_status_update() -> None:
        status = coordinator.data
        if status is None:
            return
        curr = getattr(status, "machine_state", None)
        prev = prev_state[0]
        prev_state[0] = curr
        needs_initial_statistics = (
            prev == MachineState.OFF
            and curr is not None
            and curr != MachineState.OFF
            and stats_coordinator.data is None
        )
        if (
            curr in _FINISHED_STATES and prev not in _FINISHED_STATES
        ) or needs_initial_statistics:
            config_entry.async_create_background_task(
                hass,
                stats_coordinator.async_request_refresh(),
                name=f"{DOMAIN}_{config_entry.entry_id}_stats_refresh",
            )

    return coordinator.async_add_listener(_on_status_update)


def _extract_error_code(status: Any) -> int | None:
    if isinstance(status, WashingMachineStatus):
        return status.error
    return None


def _register_appliance_error_listener(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    coordinator: DataUpdateCoordinator[Any],
    appliance_type: str,
) -> Callable[[], None]:
    """Register a coordinator listener that posts appliance error notifications and dismisses them when cleared."""
    entry_id = config_entry.entry_id
    notif_id = NOTIF_ID_WASH_ERROR.format(entry_id)
    unknown_err_msg = "Unknown washing machine error code: %s"
    lang = config_entry.data.get(CONF_KEY_PROGRAM_LANGUAGE, hass.config.language)

    profile = washer_model_profile(config_entry.data)

    def _log_unknown_error(code: int) -> None:
        if code in profile.unverified_error_codes:
            _LOGGER.info(
                "%s firmware error code %s: meaning unverified", profile.model, code
            )
        else:
            _LOGGER.warning(unknown_err_msg, code)

    initial_error = _extract_error_code(coordinator.data)
    prev_error: list[int | None] = [initial_error]

    if initial_error is not None and initial_error > 0:
        notif_strings = get_appliance_error_notification_strings(
            appliance_type, initial_error, lang
        )
        if notif_strings is not None:
            title, message = notif_strings
            pn_async_create(hass, message, title=title, notification_id=notif_id)
        else:
            _log_unknown_error(initial_error)

    def _on_status_update() -> None:
        status = coordinator.data
        if status is None:
            return
        curr_error = _extract_error_code(status)
        if profile.preserve_error_on_missing_read and curr_error is None:
            return
        prior_error = prev_error[0]
        prev_error[0] = curr_error

        if curr_error == prior_error:
            return

        if curr_error is not None and curr_error > 0:
            notif_strings = get_appliance_error_notification_strings(
                appliance_type, curr_error, lang
            )
            if notif_strings is not None:
                title, message = notif_strings
                pn_async_create(hass, message, title=title, notification_id=notif_id)
            else:
                _log_unknown_error(curr_error)
        elif prior_error is not None and prior_error > 0:
            pn_async_dismiss(hass, notif_id)

    return coordinator.async_add_listener(_on_status_update)


def _register_wash_error_listener(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    coordinator: DataUpdateCoordinator[Any],
) -> Callable[[], None]:
    return _register_appliance_error_listener(hass, config_entry, coordinator, "washer")


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        if uses_cbdo_profile(entry.data):
            entry_data = hass.data.get(DOMAIN, {}).get(entry.entry_id, {})
            remember_start(hass, entry.entry_id, entry_data.get(DATA_KEY_COORDINATOR))
        _remove_entry_runtime(hass, entry.entry_id)
    return unload_ok


@callback
def _remove_entry_runtime(hass: HomeAssistant, entry_id: str) -> None:
    """Remove polling listeners and runtime data on unload or failed setup."""
    entry_data = hass.data.get(DOMAIN, {}).pop(entry_id, {})
    for key in (DATA_KEY_STATS_REFRESH_UNSUB, DATA_KEY_WASH_ERROR_UNSUB):
        if (unsub := entry_data.get(key)) is not None:
            unsub()
    if DOMAIN in hass.data and not hass.data[DOMAIN]:
        del hass.data[DOMAIN]


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Release the in-memory interlock when the entry itself is deleted."""
    hass.data.pop(f"{DOMAIN}_start_interlock_{entry.entry_id}", None)
