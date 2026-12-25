"""Explicit field allowlist. No entry contents or network traffic."""

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .client.model import WashingMachineStatus
from .const import DATA_KEY_COORDINATOR, DATA_KEY_STATS_COORDINATOR, DOMAIN


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    runtime = hass.data.get(DOMAIN, {}).get(entry.entry_id, {})
    coordinator = runtime.get(DATA_KEY_COORDINATOR)
    status = getattr(coordinator, "data", None)
    if not isinstance(status, WashingMachineStatus):
        return {"available": False}
    counters = runtime.get(DATA_KEY_STATS_COORDINATOR)
    return {
        "available": coordinator.last_update_success,
        "confirmed": coordinator.status_confirmed,
        "fresh": coordinator.status_fresh,
        "state": status.machine_state.code,
        "PrPh": status.program_state.code,
        "RemTime": status.remaining_minutes,
        "delay_minutes": status.delay_value,
        "DryT": status.dry_target.code if status.dry_target is not None else None,
        "statistics_prepare_rejected": getattr(
            counters, "statistics_prepare_rejected", None
        ),
    }
