"""Set up a single model on the local network without discovery or account access."""

from typing import Any

import aiohttp
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.const import CONF_IP_ADDRESS, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import probatio as vol

from .client import CandyClient, CandyStatusNotReady
from .compatibility import MINIMUM_HA, supported_core
from .const import DOMAIN
from .model_profiles import CBDO485TWME_PROFILE as PROFILE
from .provisioning import ControlConflict, check_conflict, prepare_entry

_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_IP_ADDRESS): str,
        vol.Required(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
        vol.Required("model", default=False): bool,
        vol.Required("control", default=False): bool,
        vol.Optional("catalog"): TextSelector(TextSelectorConfig(multiline=True)),
    }
)


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Use one read for validation. A valid reply cannot identify the exact model alone."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._validate("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._validate("reconfigure", user_input)

    async def _validate(
        self, step: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        if not supported_core():
            return self.async_abort(
                reason="unsupported_core",
                description_placeholders={"minimum": MINIMUM_HA},
            )
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                data = prepare_entry(self.hass, user_input)
            except ControlConflict:
                errors["base"] = "control_conflict"
            except TypeError, ValueError, OverflowError:
                errors["base"] = "invalid"
            else:
                await self.async_set_unique_id(DOMAIN)
                if step == "reconfigure":
                    entry = self._get_reconfigure_entry()
                    if entry.data.get(CONF_IP_ADDRESS) != data[CONF_IP_ADDRESS]:
                        return self.async_abort(reason="wrong_device")
                else:
                    self._abort_if_unique_id_configured()
                client = CandyClient(
                    async_get_clientsession(self.hass),
                    data[CONF_IP_ADDRESS],
                    data[CONF_PASSWORD],
                    True,
                    PROFILE.interface_type,
                    cbdo=True,
                    remaining_time_in_minutes=True,
                    delay_in_hours=True,
                    strict_legacy_statistics_prepare=True,
                )
                try:
                    await client.status()
                    # The other integration could have become active during the read.
                    check_conflict(self.hass, data[CONF_IP_ADDRESS])
                except ControlConflict:
                    errors["base"] = "control_conflict"
                except (
                    TimeoutError,
                    aiohttp.ClientError,
                    CandyStatusNotReady,
                    ValueError,
                    TypeError,
                    KeyError,
                    AttributeError,
                ):
                    errors["base"] = "cannot_connect"
                else:
                    if step == "reconfigure":
                        return self.async_update_reload_and_abort(
                            self._get_reconfigure_entry(), data=data
                        )
                    return self.async_create_entry(
                        title="VZ Candy " + PROFILE.model, data=data
                    )
        return self.async_show_form(step_id=step, data_schema=_SCHEMA, errors=errors)
