"""Set up the CBDO locally, with optional one-time catalog retrieval."""

import json
from typing import Any, cast

import aiohttp
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.const import CONF_EMAIL, CONF_IP_ADDRESS, CONF_PASSWORD
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import probatio as vol

from .client import CandyClient, CandyStatusNotReady
from .client.cloud_setup import CloudSetupError, fetch_catalog
from .client.discovery import discover_washers
from .client.key_recovery import recover_washer_key
from .compatibility import MINIMUM_HA, supported_core
from .const import DOMAIN
from .model_profiles import CBDO485TWME_PROFILE as PROFILE
from .provisioning import (
    ControlConflict,
    check_conflict,
    prepare_entry,
    validate_local_address,
)

_PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
_USER_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_IP_ADDRESS, default=""): str,
        vol.Optional(CONF_PASSWORD, default=""): _PASSWORD,
        vol.Required("model", default=False): bool,
        vol.Required("control", default=False): bool,
        vol.Required("automatic", default=False): bool,
        vol.Optional("catalog"): TextSelector(TextSelectorConfig(multiline=True)),
    }
)
_RECONFIGURE_SCHEMA = _USER_SCHEMA.extend({vol.Required(CONF_IP_ADDRESS): str})
_MANUAL_ADDRESS = "manual"
_CLOUD_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EMAIL): str,
        vol.Required(CONF_PASSWORD): _PASSWORD,
    }
)
_READ_ERRORS = (
    TimeoutError,
    aiohttp.ClientError,
    CandyStatusNotReady,
    ValueError,
    TypeError,
    KeyError,
    AttributeError,
)


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Use confirmed local telemetry and optional account matching during setup."""

    VERSION = 1
    _pending: tuple[str, dict[str, Any]] | None = None
    _discovery: tuple[dict[str, Any], tuple[str, ...]] | None = None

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
        if user_input is None:
            return self._form(step)
        if step == "user" and not user_input.get(CONF_IP_ADDRESS, "").strip():
            return await self._discover(user_input)
        if user_input.get("automatic") is True:
            return await self._automatic(step, user_input)
        return await self._complete(step, user_input)

    def _form(self, step: str, error: str | None = None) -> ConfigFlowResult:
        return self.async_show_form(
            step_id=step,
            data_schema={
                "cloud": _CLOUD_SCHEMA,
                "user": _USER_SCHEMA,
                "reconfigure": _RECONFIGURE_SCHEMA,
            }[step],
            errors={"base": error} if error else {},
        )

    async def _discover(self, form: dict[str, Any]) -> ConfigFlowResult:
        """Search the local network when the initial address is blank."""
        if form.get("model") is not True:
            return self._form("user", "invalid")
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        try:
            candidates = await discover_washers(
                self.hass, async_get_clientsession(self.hass)
            )
        except HomeAssistantError, OSError, TimeoutError, ValueError:
            return self._form("user", "discovery_failed")
        if not candidates:
            return self._form("user", "discovery_empty")
        # A blank key and address mean automatic onboarding. If a key has
        # been entered, preserve the user's explicit key/catalog choice.
        pending: dict[str, Any] = dict(
            form, automatic=form.get("automatic") is True or not form.get(CONF_PASSWORD)
        )
        self._discovery = (pending, candidates)
        return await self.async_step_discovered()

    async def async_step_discovered(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask which compatible-looking washer to verify, or allow manual entry."""
        if self._discovery is None:
            return self.async_abort(reason="discovery_not_ready")
        pending, candidates = self._discovery
        if user_input is not None:
            address = user_input[CONF_IP_ADDRESS]
            self._discovery = None
            if address == _MANUAL_ADDRESS:
                return self._form("user")
            if address not in candidates:
                return self._form("user", "invalid")
            return await self._validate("user", dict(pending, ip_address=address))
        options = {address: address for address in candidates}
        options[_MANUAL_ADDRESS] = "Manual / Manuale"
        return self.async_show_form(
            step_id="discovered",
            data_schema=vol.Schema({vol.Required(CONF_IP_ADDRESS): vol.In(options)}),
        )

    def _wrong_address(self, step: str, address: str) -> bool:
        return (
            step == "reconfigure"
            and self._get_reconfigure_entry().data.get(CONF_IP_ADDRESS) != address
        )

    async def _read_status(self, data: dict[str, Any]) -> None:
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
        await client.status()
        # The other integration could have become active during the read.
        check_conflict(self.hass, data[CONF_IP_ADDRESS])

    async def _complete(self, step: str, form: dict[str, Any]) -> ConfigFlowResult:
        try:
            data = prepare_entry(self.hass, form)
        except ControlConflict:
            return self._form(step, "control_conflict")
        except TypeError, ValueError, OverflowError:
            return self._form(step, "invalid")
        await self.async_set_unique_id(DOMAIN)
        if self._wrong_address(step, data[CONF_IP_ADDRESS]):
            return self.async_abort(reason="wrong_device")
        if step != "reconfigure":
            self._abort_if_unique_id_configured()
        try:
            await self._read_status(data)
        except ControlConflict:
            return self._form(step, "control_conflict")
        except _READ_ERRORS:
            return self._form(step, "cannot_connect")
        if step == "reconfigure":
            return self.async_update_reload_and_abort(
                self._get_reconfigure_entry(), data=data
            )
        return self.async_create_entry(title="VZ Candy " + PROFILE.model, data=data)

    async def _automatic(self, step: str, form: dict[str, Any]) -> ConfigFlowResult:
        address = form[CONF_IP_ADDRESS].strip()
        if form.get("model") is not True:
            return self._form(step, "invalid")
        try:
            validate_local_address(self.hass, address)
        except ControlConflict:
            return self._form(step, "control_conflict")
        except ValueError:
            return self._form(step, "invalid")
        if self._wrong_address(step, address):
            return self.async_abort(reason="wrong_device")
        await self.async_set_unique_id(DOMAIN)
        if step != "reconfigure":
            self._abort_if_unique_id_configured()
        try:
            key = await recover_washer_key(async_get_clientsession(self.hass), address)
        except aiohttp.ClientError, TimeoutError, ValueError:
            return self._form(step, "key_recovery_failed")
        if form.get(CONF_PASSWORD) not in ("", None, key):
            return self._form(step, "key_recovery_failed")
        recovered: dict[str, Any] = dict(form, password=key, automatic=False)
        if not recovered.get("control") or recovered.get("catalog", "").strip():
            return await self._complete(step, recovered)
        # Validate a complete read-only entry and a second local reading before
        # offering cloud sign-in. No cloud request is made without user input.
        try:
            data = prepare_entry(self.hass, dict(recovered, control=False))
            await self._read_status(data)
        except ControlConflict:
            return self._form(step, "control_conflict")
        except _READ_ERRORS:
            return self._form(step, "cannot_connect")
        self._pending = (step, recovered)
        return await self.async_step_cloud()

    async def async_step_cloud(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Retrieve the catalog once, without retaining credentials or tokens."""
        if self._pending is None:
            return self.async_abort(reason="cloud_not_ready")
        if user_input is None:
            return self._form("cloud")
        step, form = self._pending
        try:
            check_conflict(self.hass, form[CONF_IP_ADDRESS].strip())
        except ControlConflict:
            return self._form("cloud", "control_conflict")
        email = user_input[CONF_EMAIL].strip()
        password = user_input[CONF_PASSWORD]
        if not email or not password:
            return self._form("cloud", "cloud_failed")
        try:
            catalog = await fetch_catalog(email, password, form[CONF_PASSWORD])
        except CloudSetupError:
            return self._form("cloud", "cloud_failed")
        result = await self._complete(step, dict(form, catalog=json.dumps(catalog)))
        if result["type"] == "form":
            return self._form("cloud", cast(dict[str, str], result["errors"])["base"])
        self._pending = None
        return result
