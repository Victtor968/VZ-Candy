"""Confirmed appliance counter reads and maintenance statistics refreshes."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import timedelta
import logging
from typing import Any

from homeassistant.components.sensor import SensorExtraStoredData
from homeassistant.const import MAX_LENGTH_STATE_STATE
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
    partial_read = False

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


def parse_counter(value: object) -> int | None:
    """Only restore nonnegative decimal counters representable as HA states."""
    text = str(value)
    if len(text) <= MAX_LENGTH_STATE_STATE and text.isascii() and text.isdecimal():
        return int(text)
    return None


def last_counter_state(
    hass: HomeAssistant, entity_id: str, *, include_native: bool = True
) -> State | None:
    """Prefer live or saved display values, then the same sensor's native data."""
    state = hass.states.get(entity_id)
    if state is not None and parse_counter(state.state) is not None:
        return state

    stored = restore_state.async_get(hass).async_get_stored_state(entity_id)
    if stored is None:
        return None
    if parse_counter(stored.state.state) is not None:
        return stored.state
    if include_native and stored.extra_data is not None:
        data = SensorExtraStoredData.from_dict(stored.extra_data.as_dict())
        if data is None or data.native_unit_of_measurement is not None:
            return None
        total = parse_counter(data.native_value)
        if total is not None:
            return State(entity_id, str(total), stored.state.attributes)
    return None
