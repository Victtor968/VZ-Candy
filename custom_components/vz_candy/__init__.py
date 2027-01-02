"""The Candy integration."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import timedelta
import logging
from pathlib import Path
from time import monotonic
from typing import Any

import aiohttp
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.persistent_notification import (
    async_create as pn_async_create,
    async_dismiss as pn_async_dismiss,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_IP_ADDRESS, CONF_PASSWORD, MAX_LENGTH_STATE_STATE
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.aiohttp_client import (
    async_create_clientsession,
    async_get_clientsession,
)
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import (
    CandyClient,
    CandyStatisticsPrepareRejected,
    CandyStatusNotReady,
    parse_wash_programs,
    prevent_write_replay,
)
from .client.model import (
    MachineState,
    WashingMachineStatistics,
    WashingMachineStatus,
    WashingMachineWashProgram,
    WashProgramState,
    confirmed_error_code,
)
from .compatibility import MINIMUM_HA, supported_core
from .const import (
    CONF_KEY_INTERFACE_TYPE,
    CONF_KEY_MODE,
    CONF_KEY_PROGRAM_LANGUAGE,
    CONF_KEY_PROGRAMS,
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
from .model_profiles import WasherModelProfile, uses_cbdo_profile, washer_model_profile
from .provisioning import validate_entry
from .schedule import remember_start, restore_start
from .statistics import CandyWashingStatisticsCoordinator
from .status_coordinator import (
    STATUS_CACHE_MAX_AGE,
    CandyStatusCoordinator as CBDOCoordinator,
    StartInterlock,
)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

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


class _StatusPoll:
    """Keep the last telemetry and failure history private to one entry."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        client: CandyClient,
        profile: WasherModelProfile,
        *,
        cbdo: bool,
        programs: list[WashingMachineWashProgram] | None = None,
    ) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.profile = profile
        self.cbdo = cbdo
        # A registered entity identifies the appliance type even before it responds.
        # Use an unconfirmed offline status so an existing entry can load without it.
        self.last_known_status = _restore_last_known_status(hass, entry_id)
        if self.last_known_status is not None:
            _LOGGER.debug(
                "Pre-populated last_known_status from HA state machine: %s",
                type(self.last_known_status).__name__,
            )

        self.consecutive_timeouts = 0
        self.first_no_get: float | None = None

        self.coordinator = CBDOCoordinator(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL_ACTIVE,
            update_method=self.async_update,
            client=client,
            profile=profile,
            programs=programs,
        )

    async def async_update(self) -> WashingMachineStatus:
        coordinator = self.coordinator
        entry = self.hass.data.get(DOMAIN, {}).get(self.entry_id, {})
        if entry.get(DATA_KEY_WRITE_PENDING, 0) > 0 and (
            self.cbdo or self.last_known_status is not None
        ):
            _LOGGER.debug(
                "Skipping coordinator poll for %s: write operation pending", DOMAIN
            )
            coordinator.defer_status_poll()
            if self.last_known_status is not None:
                return self.last_known_status
            raise UpdateFailed("Status read deferred: appliance command pending")

        prev_state = getattr(self.last_known_status, "machine_state", None)
        can_infer_off = (
            prev_state in _OFF_INFERRED_STATES or prev_state == MachineState.OFF
        )
        # The short timeout includes the rate limiter and WiFi jitter. Active or
        # scheduled cycles still use the full retry budget.
        client = coordinator.client
        try:
            fetch = client.status() if can_infer_off else client.status_with_retry()
            async with asyncio.timeout(7 if can_infer_off else 40):
                status = await fetch
                coordinator.confirm_status_read(status)
                _LOGGER.debug("Fetched appliance status (%s)", type(status).__name__)
                self.last_known_status = status
                self.consecutive_timeouts = 0
                self.first_no_get = None
                coordinator.update_interval = self._poll_interval(status)
                return status
        except CandyStatusNotReady as err:
            return self._not_ready(err)
        except (TimeoutError, aiohttp.ClientError) as err:
            return self._unreachable(err, prev_state, can_infer_off)
        except Exception as err:
            coordinator.status_confirmed = False
            raise UpdateFailed(
                f"Error communicating with API: {type(err).__name__}"
            ) from err

    def _poll_interval(self, status: WashingMachineStatus) -> timedelta:
        if (
            self.profile.active_poll_interval is not None
            and isinstance(status, WashingMachineStatus)
            and status.machine_state
            in {
                MachineState.RUNNING,
                MachineState.PAUSED,
                MachineState.DELAYED_START_SELECTION,
                MachineState.DELAYED_START_PROGRAMMED,
            }
        ):
            return self.profile.active_poll_interval
        return SCAN_INTERVAL_ACTIVE

    def _not_ready(self, err: CandyStatusNotReady) -> WashingMachineStatus:
        # A reply confirms reachability only. Never renew the cached read's age.
        self.coordinator.status_confirmed = False
        self.consecutive_timeouts = 0
        now = monotonic()
        if self.first_no_get is None:
            self.first_no_get = now
        age = self.coordinator.status_age
        if age is None:
            # A restored offline status has no confirmed read timestamp.
            age = now - self.first_no_get
        if self.last_known_status is not None and age < STATUS_CACHE_MAX_AGE:
            return self.last_known_status
        self.last_known_status = None
        raise UpdateFailed(str(err)) from err

    def _unreachable(
        self,
        err: TimeoutError | aiohttp.ClientError,
        prev_state: MachineState | None,
        can_infer_off: bool,
    ) -> WashingMachineStatus:
        self.coordinator.status_confirmed = False
        self.consecutive_timeouts += 1
        last = self.last_known_status
        if last is not None and prev_state == MachineState.DELAYED_START_PROGRAMMED:
            # A transient dropout does not cancel a scheduled wash.
            if self.consecutive_timeouts < MAX_CONSECUTIVE_TIMEOUTS:
                return last
            raise UpdateFailed("Unconfirmed delayed start") from err
        if last is None or not can_infer_off:
            raise UpdateFailed(
                f"Error communicating with API: {type(err).__name__}"
            ) from err

        self.coordinator.update_interval = SCAN_INTERVAL_RESTING
        if prev_state != MachineState.OFF:
            if self.consecutive_timeouts < MAX_CONSECUTIVE_TIMEOUTS:
                _LOGGER.debug(
                    "Device at %s is unreachable (attempt %d/%d, last state: %s). "
                    "Retrying in %s.",
                    DOMAIN,
                    self.consecutive_timeouts,
                    MAX_CONSECUTIVE_TIMEOUTS,
                    prev_state,
                    SCAN_INTERVAL_RESTING,
                )
                return last
            _LOGGER.debug(
                "Device at %s is unreachable after %d attempts (last state: %s). "
                "Assuming it was powered off.",
                DOMAIN,
                self.consecutive_timeouts,
                prev_state,
            )
        self.last_known_status = _make_off_status(last)
        return self.last_known_status


class _StatisticsPoll:
    """Coordinate counter reads with telemetry and pending appliance commands."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        status: CBDOCoordinator,
        *,
        cbdo: bool,
    ) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.status = status
        self.cbdo = cbdo
        self.last_known_statistics = _restore_last_known_statistics(
            hass, entry_id, allow_native_only=False
        )
        self.coordinator = CandyWashingStatisticsCoordinator(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_statistics",
            update_interval=timedelta(hours=1),
            update_method=self.async_update,
        )

    async def async_update(self) -> WashingMachineStatistics | None:
        self.coordinator.partial_read = False
        entry = self.hass.data.get(DOMAIN, {}).get(self.entry_id, {})
        if entry.get(DATA_KEY_WRITE_PENDING, 0) > 0 and (
            self.cbdo or self.last_known_statistics is not None
        ):
            _LOGGER.debug("Skipping statistics poll: write operation pending")
            self.coordinator.statistics_stale = True
            if self.last_known_statistics is not None:
                return self.last_known_statistics
            raise UpdateFailed("Statistics deferred: appliance command pending")
        if getattr(self.status.data, "machine_state", None) == MachineState.OFF:
            # An offline washer without a cached counter remains unknown.
            self.coordinator.statistics_stale = True
            return self.last_known_statistics

        domain_data = self.hass.data.setdefault(DOMAIN, {}).setdefault(
            self.entry_id, {}
        )
        domain_data[DATA_KEY_WRITE_PENDING] = (
            domain_data.get(DATA_KEY_WRITE_PENDING, 0) + 1
        )
        self.status.statistics_pending = True
        try:
            self.status.async_update_listeners()
            return await self._async_fetch()
        finally:
            domain_data[DATA_KEY_WRITE_PENDING] -= 1
            self.status.finish_statistics(
                command_pending=domain_data[DATA_KEY_WRITE_PENDING] > 0
            )

    async def _async_fetch(self) -> WashingMachineStatistics | None:
        stats_coordinator = self.coordinator
        try:
            async with asyncio.timeout(40):
                stats = await self.status.client.statistics_with_retry()

                stats_coordinator.statistics_prepare_rejected = False
                if any(
                    len(str(value)) > MAX_LENGTH_STATE_STATE
                    for value in (
                        stats.total_cycles,
                        stats.total_drying_cycles,
                        stats.drying_cotton_cycles,
                        stats.drying_synthetic_cycles,
                    )
                ):
                    raise ValueError("Counter exceeds Home Assistant state limit")
                previous = self.last_known_statistics or stats_coordinator.data
                if previous is not None and stats.regresses(previous):
                    stats_coordinator.statistics_stale = True
                    return previous
                stats_coordinator.statistics_stale = stats.total_drying_cycles is None
                stats_coordinator.partial_read = stats.total_drying_cycles is None
                self.last_known_statistics = stats
                return stats
        except CandyStatisticsPrepareRejected:
            # A firmware response is not a transport failure or a new counter.
            if not stats_coordinator.statistics_prepare_rejected:
                _LOGGER.info(
                    "Appliance rejected statistics preparation; preserving any confirmed counters"
                )
            stats_coordinator.statistics_prepare_rejected = True
            stats_coordinator.statistics_stale = True
            return self.last_known_statistics
        except (
            aiohttp.ClientError,
            TimeoutError,
            ValueError,
            TypeError,
            KeyError,
        ) as err:
            # Only an explicit refusal of this preparation carries that label.
            stats_coordinator.statistics_prepare_rejected = False
            stats_coordinator.statistics_stale = True
            self.status.status_confirmed = False
            if self.last_known_statistics is not None:
                _LOGGER.warning(
                    "Failed to fetch statistics (%s); returning last known value.",
                    type(err).__name__,
                )
                return self.last_known_statistics
            raise UpdateFailed(
                f"Error fetching statistics: {type(err).__name__}"
            ) from err


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Serve the bundled, read-only dashboard resources at a dedicated URL."""
    if "http" in hass.config.components:
        frontend = Path(__file__).parent / "dashboard" / "frontend"
        await hass.http.async_register_static_paths(
            [StaticPathConfig("/vz_candy/dashboard", str(frontend), False)]
        )
    return True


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

    # Install middleware through HA so its redirect checks and cleanup remain
    # in place. Per-request middlewares would replace the HA middleware chain.
    control = config_entry.data.get(CONF_KEY_MODE) == MODE_FULL_CONTROL
    session = (
        async_create_clientsession(hass, middlewares=(prevent_write_replay,))
        if control
        else async_get_clientsession(hass)
    )
    profile = washer_model_profile(config_entry.data)
    cbdo = uses_cbdo_profile(config_entry.data)
    client = CandyClient(
        session,
        ip_address,
        encryption_key,
        use_encryption,
        profile.interface_type or interface_type,
        cbdo=cbdo,
        write_enabled=control,
        remaining_time_in_minutes=profile.remaining_time_in_minutes,
        delay_in_hours=profile.delay_in_hours,
        idle_delay_sentinel=profile.idle_delay_sentinel,
        strict_legacy_statistics_prepare=profile.strict_legacy_statistics_prepare,
    )

    coordinator = _StatusPoll(
        hass,
        config_entry.entry_id,
        client,
        profile,
        cbdo=cbdo,
        programs=(
            parse_wash_programs(config_entry.data.get(CONF_KEY_PROGRAMS, []))
            if cbdo
            else None
        ),
    ).coordinator
    # Retain only the safety latch across entry reloads, never cached permission.
    coordinator.start_interlock = hass.data.setdefault(
        f"{DOMAIN}_start_interlock_{config_entry.entry_id}", StartInterlock()
    )
    await coordinator.async_config_entry_first_refresh()
    restore_start(hass, config_entry.entry_id, coordinator)

    hass.data.setdefault(DOMAIN, {})[config_entry.entry_id] = {
        DATA_KEY_COORDINATOR: coordinator,
        DATA_KEY_CLIENT: client,
    }

    @callback
    def clean_failed_setup() -> None:
        _remove_entry_runtime(hass, config_entry.entry_id)

    config_entry.async_on_unload(clean_failed_setup)

    # First refresh has either provided a checked washer status (including
    # a restored offline snapshot) or aborted setup. This domain has one model.
    statistics = _StatisticsPoll(hass, config_entry.entry_id, coordinator, cbdo=cbdo)
    stats_coordinator = statistics.coordinator
    last_known_statistics = statistics.last_known_statistics
    if last_known_statistics is not None:
        # Seed the coordinator with the restored value so we skip the initial
        # network fetch (which would retry 3× against an offline machine).
        stats_coordinator.statistics_stale = True
        stats_coordinator.async_set_updated_data(last_known_statistics)
    elif coordinator.data.machine_state != MachineState.OFF:
        # Native-only values protect against a regressive first live reply
        # without suppressing the startup read of an online machine.
        statistics.last_known_statistics = _restore_last_known_statistics(
            hass, config_entry.entry_id
        )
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

    unsub_wash_error = _register_wash_error_listener(hass, config_entry, coordinator)
    hass.data[DOMAIN][config_entry.entry_id][DATA_KEY_WASH_ERROR_UNSUB] = (
        unsub_wash_error
    )

    await hass.config_entries.async_forward_entry_setups(config_entry, PLATFORMS)

    stats_coord = (
        hass.data.get(DOMAIN, {})
        .get(config_entry.entry_id, {})
        .get(DATA_KEY_STATS_COORDINATOR)
    )
    if stats_coord is not None and stats_coord.data is None:
        restored = _restore_last_known_statistics(hass, config_entry.entry_id)
        if restored is not None:
            statistics.last_known_statistics = restored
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

    # A reload removes this listener, but not a persistent notification.
    # Retain only the last code, never a cached permission to send commands.
    error_key = f"{DOMAIN}_last_error_{entry_id}"

    @callback
    def _on_status_update() -> None:
        curr_error = confirmed_error_code(coordinator.data)
        if curr_error is None or curr_error == hass.data.get(error_key):
            return
        if curr_error == 0:
            if hass.data.pop(error_key, None) is not None:
                pn_async_dismiss(hass, notif_id)
            return
        hass.data[error_key] = curr_error
        notif_strings = get_appliance_error_notification_strings(
            appliance_type, curr_error, lang
        )
        if notif_strings is not None:
            title, message = notif_strings
            pn_async_create(hass, message, title=title, notification_id=notif_id)
        else:
            _log_unknown_error(curr_error)

    _on_status_update()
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
    hass.data.pop(f"{DOMAIN}_last_error_{entry.entry_id}", None)
