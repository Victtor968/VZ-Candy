"""Shared remote command readiness and transport protection for Candy buttons."""

from __future__ import annotations

import asyncio
import logging
from typing import cast

import aiohttp
from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_IP_ADDRESS
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)

from .client import CandyClient, CandyCommandRejected
from .client.model import WashingMachineStatus
from .client.responses import CandyCommandHTTPError, WriteResult
from .const import (
    CONF_KEY_INTERFACE_TYPE,
    CONF_KEY_MODE,
    DATA_KEY_COORDINATOR,
    DATA_KEY_WRITE_PENDING,
    DOMAIN,
    MODE_FULL_CONTROL,
)
from .helpers import command_settling_delay, remote_control_enabled
from .provisioning import ControlConflict, check_conflict
from .status_coordinator import (
    STATUS_CACHE_MAX_AGE,
    CandyStatusCoordinator as CBDOCoordinator,
)

_LOGGER = logging.getLogger(__name__)


def _start_settings(status: WashingMachineStatus) -> tuple[object, ...]:
    """Capture the registers used by selectors when no local override exists."""
    return (
        status.program_code,
        status.recipe_id,
        status.temp,
        status.spin_speed,
        status.soil_level,
        status.dry_target,
    )


class CandyRemoteButton(CoordinatorEntity, ButtonEntity):
    _attr_has_entity_name = True
    _appliance_name = "appliance"
    _allow_cached_stop = False

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        config_entry: ConfigEntry,
        client: CandyClient,
    ) -> None:
        super().__init__(coordinator)
        self.config_entry = config_entry
        self.config_id = config_entry.entry_id
        self._client = client
        self._validating_snapshot: object | None = None

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.coordinator.data is not None
            and remote_control_enabled(self.coordinator.data)
            and self._command_ready()
        )

    def _command_ready(self) -> bool:
        pending = self.hass.data[DOMAIN][self.config_id].get(DATA_KEY_WRITE_PENDING, 0)
        if self._validating_snapshot is not None:
            pending -= 1  # The current command already owns one pending slot.
        if self._allow_cached_stop:
            # Stop can queue behind a statistics read, but not another write.
            age = getattr(self.coordinator, "status_age", None)
            statistics_pending = bool(
                getattr(self.coordinator, "statistics_pending", False)
            )
            return (
                age is not None
                and age < STATUS_CACHE_MAX_AGE
                and pending <= int(statistics_pending)
            )
        if pending != 0:
            return False
        if getattr(self.coordinator, "status_fresh", False):
            return True
        return (
            self._validating_snapshot is not None
            and isinstance(self.coordinator, CBDOCoordinator)
            and self.coordinator.deferred_command_valid(self._validating_snapshot)
        )

    def _require_available(self) -> None:
        try:
            check_conflict(self.hass, self.config_entry.data[CONF_IP_ADDRESS])
        except ControlConflict as exc:
            raise HomeAssistantError("Candy is active at this address") from exc
        if (
            self.config_entry.data.get(CONF_KEY_MODE) != MODE_FULL_CONTROL
            or self.hass.data.get(DOMAIN, {})
            .get(self.config_id, {})
            .get(DATA_KEY_COORDINATOR)
            is not self.coordinator
            or not self.available
        ):
            raise HomeAssistantError(
                f"{self._appliance_name.capitalize()} command is unavailable: "
                "refresh appliance status and try again"
            )

    def _validate_queued_command(
        self, snapshot: object, program: int, start_settings: tuple[object, ...] | None
    ) -> None:
        # Only the synchronous final check may use the admitted snapshot.
        self._validating_snapshot = snapshot
        try:
            self._require_available()
            current = self.coordinator.data
            if (
                not isinstance(current, WashingMachineStatus)
                or current.program != program
            ):
                raise HomeAssistantError(
                    "Washer command is unavailable: appliance program changed"
                )
            # A poll that held the HTTP lock before Start can finish while the
            # command waits. Stop only targets PrNm and needs no setting checks.
            if (
                start_settings is not None
                and _start_settings(current) != start_settings
            ):
                raise HomeAssistantError(
                    "Washer command is unavailable: appliance settings changed"
                )
        finally:
            self._validating_snapshot = None

    async def _send_command_and_refresh(
        self, query_string: str, *, start: bool = False
    ) -> None:
        self._require_available()
        snapshot = cast(WashingMachineStatus, self.coordinator.data)
        program = snapshot.program
        start_settings = _start_settings(snapshot) if start else None

        def validate() -> None:
            self._validate_queued_command(snapshot, program, start_settings)
            cast(CBDOCoordinator, self.coordinator).before_write()
            if start:
                # The client calls this after its lock and limiter, immediately
                # before HTTP. A timeout or cancellation can still mean delivery.
                cast(CBDOCoordinator, self.coordinator).start_interlock.pending = True

        data = self.hass.data[DOMAIN][self.config_id]
        data[DATA_KEY_WRITE_PENDING] = data.get(DATA_KEY_WRITE_PENDING, 0) + 1
        self.coordinator.async_update_listeners()
        interface_type = self.config_entry.data.get(CONF_KEY_INTERFACE_TYPE, "")
        settling_delay = command_settling_delay(interface_type)
        try:
            with self._client.command_guard(validate):
                if start:
                    result = await self._client.send_washer_start(query_string)
                else:
                    result = await self._client.send_command(query_string)
            if result is WriteResult.UNCONFIRMED:
                _LOGGER.warning(
                    "Empty Candy write reply. Execution unconfirmed. Verify appliance status before any further command."
                )
            await asyncio.sleep(settling_delay)
        except CandyCommandRejected as err:
            if start:
                cast(CBDOCoordinator, self.coordinator).start_interlock.pending = False
            await asyncio.sleep(settling_delay)
            raise HomeAssistantError(str(err)) from err
        except aiohttp.ClientConnectorError:
            if start:
                cast(CBDOCoordinator, self.coordinator).start_interlock.pending = False
            await asyncio.sleep(settling_delay)
            raise HomeAssistantError(
                f"Cannot connect to {self._appliance_name}. "
                "Refresh its status before trying again."
            ) from None
        except TimeoutError, aiohttp.ClientError, CandyCommandHTTPError:
            await asyncio.sleep(settling_delay)
            raise HomeAssistantError(
                f"{self._appliance_name.capitalize()} command not confirmed. "
                "Check its status before retrying."
            ) from None
        except Exception:
            await asyncio.sleep(settling_delay)
            raise
        finally:
            data[DATA_KEY_WRITE_PENDING] -= 1
            self.coordinator.async_update_listeners()
            if data[DATA_KEY_WRITE_PENDING] == 0:
                await self.coordinator.async_request_refresh()
