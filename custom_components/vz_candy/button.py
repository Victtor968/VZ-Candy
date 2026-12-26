from __future__ import annotations

from typing import cast
from urllib.parse import quote, urlencode

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .client import (
    CandyClient,
    DownloadableProgram,
    WashingMachineStatus,
    WashingMachineWashProgram,
    load_downloadable_programs,
    parse_wash_programs,
    resolve_downloadable_programs,
)
from .client.model import MachineState
from .const import (
    CONF_KEY_DOWNLOADABLE_PROGRAMS,
    CONF_KEY_INTERFACE_TYPE,
    CONF_KEY_MODE,
    CONF_KEY_PROGRAM_LANGUAGE,
    CONF_KEY_PROGRAMS,
    DATA_KEY_CLIENT,
    DATA_KEY_COORDINATOR,
    DOMAIN,
    DUALTECH_DRY_TARGET_TO_VALUE,
    FLANGIA_PROGRAMS_TO_HIDE,
    MODE_FULL_CONTROL,
    PROGRAM_TYPE_DRYING,
    PROGRAM_TYPE_WASH_AND_DRY,
    PROGRAM_TYPE_WASHING,
    PROGRAM_TYPES,
    SOIL_LABELS_REVERSE,
    UNIQUE_ID_WASH_DELAY_NUMBER,
    UNIQUE_ID_WASH_DRY_SELECT,
    UNIQUE_ID_WASH_NFC_SWITCH,
    UNIQUE_ID_WASH_PROGRAM_SELECT,
    UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT,
    UNIQUE_ID_WASH_SOIL_SELECT,
    UNIQUE_ID_WASH_SPIN_SELECT,
    UNIQUE_ID_WASH_START_BUTTON,
    UNIQUE_ID_WASH_STEAM_SWITCH,
    UNIQUE_ID_WASH_STOP_BUTTON,
    UNIQUE_ID_WASH_TEMP_SELECT,
    WASH_OPTIONS,
)
from .helpers import (
    dry_target_value_for_interface,
    resolve_program_label,
    wash_device_info,
)
from .model_profiles import uses_cbdo_profile, washer_model_profile
from .provisioning import validate_program
from .remote_button import CandyRemoteButton
from .status_coordinator import CandyStatusCoordinator


async def async_setup_entry(
    hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities
) -> None:
    config_id = config_entry.entry_id
    coordinator: DataUpdateCoordinator = hass.data[DOMAIN][config_id][
        DATA_KEY_COORDINATOR
    ]
    client: CandyClient = hass.data[DOMAIN][config_id][DATA_KEY_CLIENT]

    if config_entry.data.get(CONF_KEY_MODE) != MODE_FULL_CONTROL:
        return

    if not isinstance(coordinator.data, WashingMachineStatus):
        return

    programs = parse_wash_programs(config_entry.data.get(CONF_KEY_PROGRAMS, []))
    raw_dl = config_entry.data.get(CONF_KEY_DOWNLOADABLE_PROGRAMS, [])
    nfc_entries = resolve_downloadable_programs(
        load_downloadable_programs(raw_dl),
        programs,
        cbdo=uses_cbdo_profile(config_entry.data),
    )

    buttons: list[ButtonEntity] = [
        WashStartButton(coordinator, config_entry, client, programs, nfc_entries),
        WashStopButton(coordinator, config_entry, client),
    ]
    async_add_entities(buttons)


def _validate_recipe_settings(
    nfc: DownloadableProgram, base: WashingMachineWashProgram
) -> None:
    if not (
        base.program_type == "W"
        and 1 <= nfc.position <= 255
        and 0 <= nfc.options <= 255
        and 0 <= nfc.temperature <= 90
        and 0 <= nfc.soil_level <= 3
        and (
            nfc.spin_speed is None
            or (0 <= nfc.spin_speed <= 1400 and not nfc.spin_speed % 100)
        )
        and (base.max_temperature == 255 or nfc.temperature <= base.max_temperature)
        and (
            base.max_spin_speed == 255
            or nfc.spin_speed is None
            or nfc.spin_speed <= base.max_spin_speed
        )
    ):
        raise HomeAssistantError("Invalid additional recipe settings")


def _build_dualtech_start_params(
    program: WashingMachineWashProgram,
    temp: int,
    soil: int,
    spin: int,
    opt_mask: int,
    steam: bool,
    dry: int,
    recipe_id: str | int,
    delay_minutes: int,
    *,
    use_combined_dry_parameter: bool = False,
) -> dict[str, str | int]:
    """Build URL parameters for starting a wash cycle on DualTech platforms."""
    try:
        validate_program(program)
    except ValueError as err:
        raise HomeAssistantError("Invalid catalog program") from err
    params: dict[str, str | int] = {
        "Write": 1,
        "Pa": 0,
        "Sel": 0,
        "PrNm": program.selector_position,
    }
    if not 0 <= delay_minutes <= 1380 or delay_minutes % 60:
        raise ValueError("Invalid delay")
    delay_hours = delay_minutes // 60
    if delay_hours > 0:
        params["DelMd"] = 1
        params["DelVl"] = delay_hours
    else:
        params["StSt"] = 1

    effective_opt_mask = opt_mask
    if not program.is_dry:
        if temp not in (program.default_temperature, 255):
            params["TmpTgt"] = temp
            params["TmpDf"] = program.default_temperature

        effective_soil = soil
        if effective_soil == 9:
            effective_soil = program.min_soil_level
        if effective_soil not in (program.default_soil_level, 255):
            target = program.command_soil(effective_soil, at_90=temp == 90)
            if (
                not program.min_soil_level
                <= effective_soil
                <= target
                <= program.max_soil_level
            ):
                raise HomeAssistantError("Invalid soil level for this program")
            params["SLevTgt"] = target

        if spin not in (program.default_spin_speed, 255):
            params["SpdTgt"] = spin // 100
            params["SpdDef"] = program.default_spin_speed // 100

    if effective_opt_mask > 0:
        params["OptMsk"] = effective_opt_mask

    params["Stm"] = 1 if steam else 0

    # Only the combined mode uses Dry. Standalone drying uses Option.
    params["Dry" if use_combined_dry_parameter and not program.is_dry else "Option"] = (
        dry
    )
    params["RecipeId"] = recipe_id
    params["CheckUpState"] = 0
    return params


def _build_dualtech_stop_params(program: int) -> dict[str, int]:
    """Build URL parameters for stopping a wash cycle on DualTech platforms."""
    return {
        "Write": 1,
        "StSt": 0,
        "DelMd": 0,
        "PrNm": program,
    }


class CandyWashButtonBase(CandyRemoteButton):
    _attr_has_entity_name = True

    _appliance_name = "washer"

    @property
    def device_info(self) -> DeviceInfo:
        return wash_device_info(self.config_entry)


class WashStartButton(CandyWashButtonBase):
    _attr_translation_key = "wash_start_button"

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        config_entry: ConfigEntry,
        client: CandyClient,
        programs: list[WashingMachineWashProgram],
        nfc_entries: list[tuple[DownloadableProgram, WashingMachineWashProgram]],
    ) -> None:
        super().__init__(coordinator, config_entry, client)
        self._programs = programs
        self._nfc_entries = nfc_entries

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_START_BUTTON.format(self.config_id)

    @property
    def icon(self) -> str:
        return "mdi:play-circle-outline"

    @property
    def available(self) -> bool:
        if not super().available:
            return False
        status = cast(WashingMachineStatus, self.coordinator.data)
        coordinator = cast(CandyStatusCoordinator, self.coordinator)
        return coordinator.start_interlock.allows_start(status)

    def _get_dry_target(self, registry: er.EntityRegistry) -> int:
        entity_id = registry.async_get_entity_id(
            "select", DOMAIN, UNIQUE_ID_WASH_DRY_SELECT.format(self.config_id)
        )
        if entity_id is None:
            return 0
        state = self.hass.states.get(entity_id)
        if state is None or state.state in ("unavailable", "unknown"):
            return 0
        if state.state in DUALTECH_DRY_TARGET_TO_VALUE:
            return dry_target_value_for_interface(
                state.state, self.config_entry.data[CONF_KEY_INTERFACE_TYPE]
            )
        raise ValueError(f"Unknown dry target: {state.state}")

    def _get_state(
        self, registry: er.EntityRegistry, unique_id_template: str
    ) -> str | None:
        entity_id = registry.async_get_entity_id(
            "select", DOMAIN, unique_id_template.format(self.config_id)
        )
        if entity_id is None:
            return None
        state = self.hass.states.get(entity_id)
        return state.state if state else None

    def _get_delay(self, registry: er.EntityRegistry) -> int:
        entity_id = registry.async_get_entity_id(
            "number", DOMAIN, UNIQUE_ID_WASH_DELAY_NUMBER.format(self.config_id)
        )
        state = self.hass.states.get(entity_id) if entity_id else None
        try:
            value = float(state.state) if state else -1
        except ValueError as err:
            raise HomeAssistantError("Invalid delay") from err
        if not 0 <= value <= 1380 or value % 60:
            raise HomeAssistantError("Select an explicit valid delay before starting")
        return int(value)

    def _selected_options(
        self, registry: er.EntityRegistry, program: WashingMachineWashProgram
    ) -> tuple[int, bool]:
        """Validate manual switches against the program, before recipe defaults."""
        opt_mask = 0
        for bitmask, _translation_key, uid_suffix, _name in WASH_OPTIONS:
            switch_entity_id = registry.async_get_entity_id(
                "switch", DOMAIN, f"{self.config_id}-{uid_suffix}"
            )
            switch_state = (
                self.hass.states.get(switch_entity_id) if switch_entity_id else None
            )
            if switch_state and switch_state.state == "on":
                opt_mask |= bitmask
        steam_entity_id = registry.async_get_entity_id(
            "switch", DOMAIN, UNIQUE_ID_WASH_STEAM_SWITCH.format(self.config_id)
        )
        steam_state = self.hass.states.get(steam_entity_id) if steam_entity_id else None
        steam = steam_state.state == "on" if steam_state else False
        if opt_mask & ~program.available_options or (steam and not program.steam):
            raise HomeAssistantError("Unsupported program options")
        return opt_mask, steam

    def _recipe_params(
        self,
        registry: er.EntityRegistry,
        program_name: str | None,
        recipe: tuple[DownloadableProgram, WashingMachineWashProgram] | None,
        program_type: str,
        dry: int,
    ) -> dict[str, str | int]:
        """Resolve exactly one enabled washing recipe and validate its base."""
        nfc_switch_id = registry.async_get_entity_id(
            "switch", DOMAIN, UNIQUE_ID_WASH_NFC_SWITCH.format(self.config_id)
        )
        nfc_switch_state = (
            self.hass.states.get(nfc_switch_id) if nfc_switch_id else None
        )
        nfc_active = nfc_switch_state is not None and nfc_switch_state.state == "on"
        if not nfc_active or recipe is None:
            raise ValueError(
                f"Cannot start: program '{program_name}' not found in catalog"
            )
        if program_type != PROGRAM_TYPE_WASHING:
            raise HomeAssistantError("Downloadable recipes only support washing")
        nfc, base = recipe
        _validate_recipe_settings(nfc, base)
        delay = self._get_delay(registry)
        opt_mask, steam = self._selected_options(registry, base)
        soil_target = nfc.resolve_soil_target(base)
        spin_target = (
            nfc.spin_speed if nfc.spin_speed is not None else base.max_spin_speed
        )
        return _build_dualtech_start_params(
            base,
            nfc.temperature,
            soil_target,
            spin_target,
            nfc.options | opt_mask,
            steam,
            dry,
            nfc.recipe_id,
            delay,
        )

    @staticmethod
    def _temperature_and_spin(
        program: WashingMachineWashProgram,
        temp_str: str | None,
        spin_str: str | None,
    ) -> tuple[int, int]:
        try:
            temp = (
                int(temp_str)
                if temp_str is not None and temp_str not in ("unavailable", "unknown")
                else program.default_temperature
            )
        except (ValueError, TypeError) as err:
            raise HomeAssistantError("Invalid temperature") from err

        try:
            spin = (
                int(spin_str)
                if spin_str is not None and spin_str not in ("unavailable", "unknown")
                else program.default_spin_speed
            )
        except (ValueError, TypeError) as err:
            raise HomeAssistantError("Invalid spin") from err

        if program.max_temperature == 255:
            if temp != program.default_temperature:
                raise HomeAssistantError("Invalid temperature for this program")
        elif temp != 255 and not 0 <= temp <= min(program.max_temperature, 90):
            raise HomeAssistantError("Invalid temperature for this program")
        if program.max_spin_speed == 255:
            if spin != program.default_spin_speed:
                raise HomeAssistantError("Invalid spin for this program")
        elif spin != 255 and (
            spin % 100 or not 0 <= spin <= min(program.max_spin_speed, 1400)
        ):
            raise HomeAssistantError("Invalid spin for this program")
        return temp, spin

    @staticmethod
    def _soil_level(program: WashingMachineWashProgram, soil_str: str | None) -> int:
        if program.soil_adjustable:
            try:
                soil = (
                    SOIL_LABELS_REVERSE[soil_str]
                    if soil_str is not None
                    and soil_str not in ("unavailable", "unknown")
                    else program.default_soil_level
                )
            except KeyError as err:
                raise HomeAssistantError("Invalid soil level") from err
        else:
            soil = program.default_soil_level

        if soil == 9 or (soil == 255 and program.max_soil_level > 0):
            soil = program.min_soil_level

        return soil

    def _program_params(
        self,
        registry: er.EntityRegistry,
        program: WashingMachineWashProgram,
        program_type: str,
        dry: int,
    ) -> dict[str, str | int]:
        """Validate a standard program in the selected wash or dry mode."""
        temp_str = self._get_state(registry, UNIQUE_ID_WASH_TEMP_SELECT)
        spin_str = self._get_state(registry, UNIQUE_ID_WASH_SPIN_SELECT)
        soil_str = self._get_state(registry, UNIQUE_ID_WASH_SOIL_SELECT)
        delay = self._get_delay(registry)
        temp, spin = self._temperature_and_spin(program, temp_str, spin_str)
        soil = self._soil_level(program, soil_str)

        if program.is_dry != (program_type == PROGRAM_TYPE_DRYING):
            raise HomeAssistantError("Inconsistent program type")
        if (
            program_type == PROGRAM_TYPE_WASH_AND_DRY
            and program.dry_supported
            and dry == 0
        ):
            raise ValueError(
                "Cannot start wash and dry cycle without a valid dry target setting"
            )

        if program.is_dry:
            # The write only identifies the program by PrNm. Option is a
            # user-selected target, and PrCode only disambiguates telemetry.
            if any(
                other is not program
                and other.is_dry
                and other.selector_position == program.selector_position
                for other in self._programs
            ):
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="ambiguous_drying_program",
                )
            if dry == 0:
                raise ValueError(
                    "Cannot start drying cycle without a valid dry target setting"
                )
            temp = 0
            spin = 0
            soil = 0
            steam = False
            opt_mask = 0
        else:
            opt_mask, steam = self._selected_options(registry, program)

        profile = washer_model_profile(self.config_entry.data, allow_local=False)
        use_combined_dry_parameter = (
            program_type == PROGRAM_TYPE_WASH_AND_DRY
            and program.is_wash_and_dry
            and dry in profile.combined_dry_targets
        )
        if program_type == PROGRAM_TYPE_WASH_AND_DRY and not use_combined_dry_parameter:
            raise HomeAssistantError("Unsupported combined program or drying level")
        return _build_dualtech_start_params(
            program,
            temp,
            soil,
            spin,
            opt_mask,
            steam,
            dry,
            0,
            delay,
            use_combined_dry_parameter=use_combined_dry_parameter,
        )

    async def async_press(self) -> None:
        registry = er.async_get(self.hass)
        dry = self._get_dry_target(registry)

        self._require_available()
        program_type = self._get_state(registry, UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT)
        if program_type not in PROGRAM_TYPES or (
            program_type == PROGRAM_TYPE_WASHING and dry
        ):
            raise HomeAssistantError("Inconsistent washing or drying selection")
        program_name = self._get_state(registry, UNIQUE_ID_WASH_PROGRAM_SELECT)
        lang = self.config_entry.data.get(
            CONF_KEY_PROGRAM_LANGUAGE, self.hass.config.language
        )
        selection = resolve_program_label(
            program_name, lang, self._programs, self._nfc_entries
        )
        if selection.ambiguity:
            raise HomeAssistantError(
                f"Ambiguous {selection.ambiguity} label in local catalog"
            )
        program = selection.standard
        if program and (
            program.name in FLANGIA_PROGRAMS_TO_HIDE
            or "autoclean" in program.name.lower()
        ):
            raise HomeAssistantError("Maintenance commands are disabled")

        if program is None:
            params = self._recipe_params(
                registry, program_name, selection.recipe, program_type, dry
            )
        else:
            params = self._program_params(registry, program, program_type, dry)
        await self._send_command_and_refresh(
            urlencode(params, quote_via=quote), start=True
        )


class WashStopButton(CandyWashButtonBase):
    _attr_translation_key = "wash_stop_button"
    _allow_cached_stop = True

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_STOP_BUTTON.format(self.config_id)

    @property
    def icon(self) -> str:
        return "mdi:stop-circle-outline"

    @property
    def available(self) -> bool:
        if not super().available:
            return False
        status = cast(WashingMachineStatus, self.coordinator.data)
        return status.machine_state not in {MachineState.IDLE, MachineState.OFF}

    async def async_press(self) -> None:
        status = cast(WashingMachineStatus, self.coordinator.data)
        params = _build_dualtech_stop_params(status.program)
        await self._send_command_and_refresh(urlencode(params, quote_via=quote))
