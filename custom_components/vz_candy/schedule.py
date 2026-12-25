"""Transfer a confirmed whole-hour start estimate across a short entry reload."""

from dataclasses import dataclass
from datetime import UTC, datetime
from time import monotonic

from homeassistant.core import HomeAssistant

from .client.model import MachineState, WashingMachineStatus
from .status_coordinator import CandyStatusCoordinator as CBDOCoordinator

_RELOAD_SECONDS = 30
_RELOAD_STARTS = "vz_candy_reload_starts"


@dataclass(frozen=True, slots=True)
class _Anchor:
    fingerprint: tuple[object, ...]
    start: datetime
    expiry: float


def _fingerprint(coordinator: CBDOCoordinator) -> tuple[object, ...] | None:
    status = coordinator.data
    if (
        not isinstance(status, WashingMachineStatus)
        or not coordinator.client.delay_in_hours
        or not coordinator.last_update_success
        or not coordinator.status_fresh
        or status.machine_state != MachineState.DELAYED_START_PROGRAMMED
        or not status.delay_value
    ):
        return None
    return (
        coordinator.client.device_ip,
        status.program,
        status.program_code,
        status.recipe_id,
        status.temp,
        status.spin_speed,
        status.dry_target,
        status.delay_value,
    )


def remember_start(hass: HomeAssistant, entry_id: str, coordinator: object) -> None:
    """Keep only the confirmed estimated time, never an authorization or telemetry."""
    if not isinstance(coordinator, CBDOCoordinator):
        return
    start = coordinator.wash_scheduled_start
    if start is None or start <= datetime.now(UTC):
        return
    if (fingerprint := _fingerprint(coordinator)) is None:
        return
    # Do not leave a pending timer or a reference to a coordinator after unload.
    now = monotonic()
    anchors = hass.data.setdefault(_RELOAD_STARTS, {})
    for old_id, anchor in list(anchors.items()):
        if anchor.expiry <= now:
            del anchors[old_id]
    anchors[entry_id] = _Anchor(fingerprint, start, now + _RELOAD_SECONDS)


def restore_start(
    hass: HomeAssistant, entry_id: str, coordinator: CBDOCoordinator
) -> None:
    """Require independent confirmation of the same program and delay on load."""
    anchors = hass.data.get(_RELOAD_STARTS)
    if not anchors:
        return
    previous = anchors.pop(entry_id, None)
    if not anchors:
        hass.data.pop(_RELOAD_STARTS)
    if previous is None:
        return
    if (
        monotonic() < previous.expiry
        and previous.start > datetime.now(UTC)
        and _fingerprint(coordinator) == previous.fingerprint
    ):
        coordinator.wash_scheduled_start = previous.start
