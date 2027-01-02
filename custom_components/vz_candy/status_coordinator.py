"""Telemetry validity, deferred polling and timing for CBDO controls."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import logging
import time
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .client import CandyClient
from .client.model import (
    MachineState,
    WashingMachineStatus,
    WashingMachineWashProgram,
    WashProgramState,
    coherent_phase,
    confirmed_error_code,
)
from .model_profiles import (
    CBDO485TWME_PROFILE,
    DEFAULT_WASHER_PROFILE,
    WasherModelProfile,
)
from .phase_interpreter import CyclePhaseInterpreter

COMMAND_STATUS_MAX_AGE = 90
STATUS_CACHE_MAX_AGE = 360


@dataclass(slots=True)
class StartInterlock:
    """Hold an attempted START until the washer leaves standby or is disarmed."""

    pending: bool = False
    fault_active: bool = False

    def allows_start(self, status: WashingMachineStatus) -> bool:
        """Check the current reading again after any time spent in the queue."""
        error = confirmed_error_code(status)
        return (
            not self.pending
            and not self.fault_active
            and coherent_phase(status)
            and (error == 0 or error in CBDO485TWME_PROFILE.unverified_error_codes)
            and status.machine_state
            in {
                MachineState.IDLE,
                MachineState.FINISHED1,
                MachineState.FINISHED2,
            }
        )

    def observe(self, status: WashingMachineStatus) -> None:
        """Only direct telemetry can rearm START. Never use inferred offline data."""
        # A missing code or the CBDO sentinel cannot clear an earlier alarm.
        error = confirmed_error_code(status)
        if (
            status.machine_state is MachineState.ERROR
            or status.program_state is WashProgramState.ERROR
            or (
                error not in (0, None)
                and error not in CBDO485TWME_PROFILE.unverified_error_codes
            )
        ):
            self.fault_active = True
        elif error == 0:
            self.fault_active = False
        if status.machine_state in {
            MachineState.RUNNING,
            MachineState.PAUSED,
            MachineState.DELAYED_START_PROGRAMMED,
            MachineState.OFF,
        } or (
            status.machine_state == MachineState.IDLE
            and status.remote_disabled
            and coherent_phase(status)
        ):
            self.pending = False


class CandyStatusCoordinator(DataUpdateCoordinator[Any]):
    """Track confirmed device state independently of the write queue."""

    def __init__(
        self,
        hass: HomeAssistant,
        logger: logging.Logger,
        name: str,
        update_interval: timedelta,
        update_method: Callable[[], Any],
        client: CandyClient,
        profile: WasherModelProfile = DEFAULT_WASHER_PROFILE,
        programs: list[WashingMachineWashProgram] | None = None,
    ) -> None:
        super().__init__(
            hass,
            logger,
            name=name,
            update_interval=update_interval,
            update_method=update_method,
        )
        self.client = client
        self._phase = CyclePhaseInterpreter(profile, programs or [])
        self._phase_snapshot: object | None = None
        self.start_interlock = StartInterlock()
        # Only a successful read confirms reachability for remote commands.
        self._status_confirmed = False
        self._deferred_status: object | None = None
        self.last_successful_read: datetime | None = None
        self._last_successful_read_monotonic: float | None = None
        self.wash_scheduled_start: datetime | None = None
        self.statistics_pending = False
        self._refresh_after_statistics = False
        # Give the firmware a request interval after the statistics exchange.
        # Route through HA's normal refresh so simultaneous requests coalesce.
        self._readback = Debouncer(
            hass,
            logger,
            cooldown=3,
            immediate=False,
            function=self._async_readback,
        )
        self._schedule_identity: tuple[Any, ...] | None = None
        self._schedule_delay: int = 0

    async def async_shutdown(self) -> None:
        """Cancel the deferred read before unloading the entry."""
        self._readback.async_shutdown()
        await super().async_shutdown()

    async def _async_readback(self) -> None:
        """Defer the read again if a new statistics exchange has started."""
        if self.statistics_pending:
            self._refresh_after_statistics = True
            return
        await self.async_request_refresh()

    def before_write(self) -> None:
        """Invalidate the old sample only after the final command checks."""
        self.status_confirmed = False
        self._refresh_after_statistics = self.statistics_pending

    def finish_statistics(self, *, command_pending: bool) -> None:
        """Reconcile a Stop completed between statistics retries."""
        self.statistics_pending = False
        # If Stop is still running, its own finally block owns the refresh.
        if self._refresh_after_statistics and not command_pending:
            self._readback.async_schedule_call()
        self._refresh_after_statistics = False
        self.async_update_listeners()

    @property
    def status_confirmed(self) -> bool:
        """Whether the latest poll produced a real status."""
        return self._status_confirmed

    @status_confirmed.setter
    def status_confirmed(self, confirmed: bool) -> None:
        # A real result (including NO GET or a failure) ends any deferral.
        self._deferred_status = None
        self._status_confirmed = confirmed

    def defer_status_poll(self) -> None:
        """Remember the exact snapshot only for a command already in flight."""
        if self.status_confirmed and not self.statistics_pending:
            self._deferred_status = self.data
        self._status_confirmed = False

    def confirm_status_read(self, status: object) -> None:
        """Record a real, successfully decoded appliance status, never cache."""
        if not isinstance(status, WashingMachineStatus):
            self.status_confirmed = False
            raise TypeError("Missing or invalid decoded CBDO status")
        age = self.status_age
        if age is None or age >= STATUS_CACHE_MAX_AGE:
            self._phase.reset()
        self._phase.observe(status)
        self._phase_snapshot = status
        self._readback.async_cancel()
        self.last_successful_read = datetime.now(UTC)
        self._last_successful_read_monotonic = time.monotonic()
        self.status_confirmed = True
        self.start_interlock.observe(status)
        # The CBDO parser has already converted DelVal from hours to minutes.
        delay = status.delay_value or 0
        identity = (
            status.program,
            status.program_code,
            status.recipe_id,
            status.temp,
            status.spin_speed,
            status.dry_target,
        )
        if status.machine_state != MachineState.DELAYED_START_PROGRAMMED:
            self.wash_scheduled_start = None
            self._schedule_identity = None
            self._schedule_delay = 0
        elif delay > 0:
            if (
                self.wash_scheduled_start is None
                or identity != self._schedule_identity
                or delay > self._schedule_delay
            ):
                self.wash_scheduled_start = self.last_successful_read + timedelta(
                    minutes=delay
                )
            self._schedule_identity = identity
            self._schedule_delay = delay
        elif identity != self._schedule_identity:
            self.wash_scheduled_start = None

    @property
    def interpreted_phase(self) -> str | None:
        """Expose interpretation only for the fresh, confirmed snapshot."""
        if self.status_fresh and self.data is self._phase_snapshot:
            return self._phase.interpreted_phase
        return None

    @property
    def status_age(self) -> float | None:
        """Return the elapsed seconds since the last confirmed device response."""
        if self._last_successful_read_monotonic is None:
            return None
        return time.monotonic() - self._last_successful_read_monotonic

    @property
    def status_fresh(self) -> bool:
        """Reject remote commands if an otherwise confirmed read has aged out."""
        return self.status_confirmed and self._within_command_window()

    def deferred_command_valid(self, snapshot: object) -> bool:
        """Allow reuse only for the original snapshot, without renewing its age."""
        return (
            snapshot is not None
            and snapshot is self._deferred_status
            and snapshot is self.data
            and self._within_command_window()
        )

    def _within_command_window(self) -> bool:
        age = self.status_age
        return (
            not self.statistics_pending
            and age is not None
            and age <= COMMAND_STATUS_MAX_AGE
        )
