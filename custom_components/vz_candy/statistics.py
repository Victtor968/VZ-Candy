"""Confirmed appliance counter reads and maintenance statistics refreshes."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import restore_state
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .client.model import WashingMachineStatistics


class CandyWashingStatisticsCoordinator(
    DataUpdateCoordinator[WashingMachineStatistics | None]
):
    """Serialise refreshes. An end-of-cycle request must get a read after the cycle."""

    statistics_prepare_rejected = False
    statistics_stale = False

    def __init__(
        self,
        hass: HomeAssistant,
        logger: logging.Logger,
        name: str,
        update_interval: timedelta,
        update_method: Callable[[], Any],
    ):
        super().__init__(
            hass,
            logger,
            name=name,
            update_interval=update_interval,
            update_method=update_method,
        )
        self._request_lock = asyncio.Lock()

    async def async_request_refresh(self) -> None:
        async with self._request_lock:
            await self.async_refresh()


def last_counter_state(hass: HomeAssistant, entity_id: str) -> State | None:
    """Prefer a live counter, then use the RestoreSensor data saved by HA."""
    state = hass.states.get(entity_id)
    if state is not None and state.state.isdecimal():
        return state

    restore_data = restore_state.async_get(hass)
    if (
        get_stored_state := getattr(restore_data, "async_get_stored_state", None)
    ) is None:
        # Older Core versions indexed stored states directly by entity ID.
        stored = getattr(restore_data, "last_states", {}).get(entity_id)
    else:
        stored = get_stored_state(entity_id)
    if stored is not None and stored.state.state.isdecimal():
        return stored.state
    return None
