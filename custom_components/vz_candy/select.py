from __future__ import annotations

from typing import Any, cast

from homeassistant.components.select import SelectEntity
from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import DeviceInfo, Entity
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)

from .client import (
    CandyClient,
    DownloadableProgram,
    WasherDryerDryTarget,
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
    DRY_TARGET_CUPBOARD_DRY,
    DRY_TARGET_NO_DRY,
    DRY_TARGET_OPTIONS_ONLY_DRY,
    FLANGIA_PROGRAMS_TO_HIDE,
    MODE_FULL_CONTROL,
    PROGRAM_TYPE_DRYING,
    PROGRAM_TYPE_WASH_AND_DRY,
    PROGRAM_TYPE_WASHING,
    PROGRAM_TYPES,
    SOIL_LABELS,
    UNIQUE_ID_WASH_DRY_SELECT,
    UNIQUE_ID_WASH_NFC_SWITCH,
    UNIQUE_ID_WASH_PROGRAM_DESCRIPTION,
    UNIQUE_ID_WASH_PROGRAM_SELECT,
    UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT,
    UNIQUE_ID_WASH_SOIL_SELECT,
    UNIQUE_ID_WASH_SPIN_SELECT,
    UNIQUE_ID_WASH_TEMP_SELECT,
)
from .helpers import (
    ProgramSelection,
    dry_target_label_for_interface,
    ensure_selection_editable,
    has_drying_collision,
    is_dualtech,
    remote_control_enabled,
    resolve_program_label,
    wash_device_info,
)
from .model_profiles import uses_cbdo_profile

_TEMP_STEPS = [0, 20, 30, 40, 60, 90]
_BASE_EVEN_SPIN_STEPS: tuple[int, ...] = (0, 400, 600, 800, 1000, 1200, 1400, 1600)


def program_description(
    hass: HomeAssistant, coordinator: DataUpdateCoordinator, config_entry: ConfigEntry
) -> CandyWashProgramDescriptionSensor:
    """Share one description across platforms, independent of setup order."""
    runtime = hass.data[DOMAIN][config_entry.entry_id]
    if "program_description" not in runtime:
        runtime["program_description"] = CandyWashProgramDescriptionSensor(
            coordinator, config_entry
        )
    return runtime["program_description"]


def _publish_linked(entity: Entity) -> None:
    """HA detaches disabled entities. Only publish to attached controls."""
    if entity.hass is not None and entity.enabled:
        entity.async_write_ha_state()


async def async_setup_entry(
    hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities
) -> None:
    config_id = config_entry.entry_id
    coordinator: DataUpdateCoordinator = hass.data[DOMAIN][config_id][
        DATA_KEY_COORDINATOR
    ]

    if config_entry.data.get(
        CONF_KEY_MODE
    ) != MODE_FULL_CONTROL or not uses_cbdo_profile(config_entry.data):
        return

    if not isinstance(coordinator.data, WashingMachineStatus):
        return

    client: CandyClient = hass.data[DOMAIN][config_id][DATA_KEY_CLIENT]
    programs = parse_wash_programs(config_entry.data.get(CONF_KEY_PROGRAMS, []))

    raw_dl = config_entry.data.get(CONF_KEY_DOWNLOADABLE_PROGRAMS, [])
    nfc_entries = resolve_downloadable_programs(
        load_downloadable_programs(raw_dl),
        programs,
        cbdo=True,
    )

    type_select = CandyWashProgramTypeSelect(
        coordinator, config_entry, client, programs
    )
    dry_select = CandyWashDrySelect(
        coordinator, config_entry, client, programs, type_select
    )

    temp_select = WashTempSelect(coordinator, config_entry, client, programs)
    spin_select = WashSpinSelect(coordinator, config_entry, client, programs)
    soil_select = WashSoilSelect(coordinator, config_entry, client, programs)
    description_sensor = program_description(hass, coordinator, config_entry)
    program_select = WashProgramSelect(
        coordinator,
        config_entry,
        client,
        programs,
        temp_select,
        spin_select,
        soil_select,
        description_sensor,
        nfc_entries,
        type_select,
        dry_select,
    )

    type_select.set_program_select(program_select)
    type_select.set_dry_select(dry_select)
    dry_select.set_program_select(program_select)
    async_add_entities(
        [
            type_select,
            program_select,
            temp_select,
            spin_select,
            soil_select,
            dry_select,
        ]
    )


class CandyWashSelectBase(CoordinatorEntity, SelectEntity):
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        config_entry: ConfigEntry,
        client: CandyClient,
        programs: list[WashingMachineWashProgram],
    ) -> None:
        super().__init__(coordinator)
        self.config_entry = config_entry
        self.config_id = config_entry.entry_id
        self._client = client
        self._programs = programs

    def _program_name(self, program: WashingMachineWashProgram) -> str:
        lang = self.config_entry.data.get(
            CONF_KEY_PROGRAM_LANGUAGE, self.hass.config.language
        )
        return program.localized_name(lang)

    @property
    def device_info(self) -> DeviceInfo:
        return wash_device_info(self.config_entry)

    @property
    def available(self) -> bool:
        return super().available and remote_control_enabled(self.coordinator.data)

    def _current_program(self) -> WashingMachineWashProgram | None:
        status = cast(WashingMachineStatus, self.coordinator.data)
        if status.program_code is not None:
            for p in self._programs:
                if (
                    p.selector_position == status.program
                    and p.pr_code == status.program_code
                ):
                    return p
        for p in self._programs:
            if p.selector_position == status.program:
                return p
        return None

    def _machine_is_idle(self) -> bool:
        status = cast(WashingMachineStatus, self.coordinator.data)
        return status.machine_state in {
            MachineState.IDLE,
            MachineState.OFF,
            MachineState.FINISHED1,
            MachineState.FINISHED2,
        }


class CandyWashProgramTypeSelect(CandyWashSelectBase):
    _attr_has_entity_name = True
    _attr_translation_key = "wash_program_type"
    _attr_icon = "mdi:tune-vertical"

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        config_entry: ConfigEntry,
        client: CandyClient,
        programs: list[WashingMachineWashProgram],
    ) -> None:
        super().__init__(coordinator, config_entry, client, programs)
        self._current_option: str | None = None
        self._program_select: WashProgramSelect | None = None
        self._dry_select: CandyWashDrySelect | None = None

    def set_program_select(self, program_select: WashProgramSelect) -> None:
        self._program_select = program_select

    def set_dry_select(self, dry_select: CandyWashDrySelect | None) -> None:
        self._dry_select = dry_select

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT.format(self.config_id)

    @property
    def available(self) -> bool:
        return super().available and self._machine_is_idle()

    @property
    def options(self) -> list[str]:
        return PROGRAM_TYPES

    @property
    def current_option(self) -> str:
        if not self._machine_is_idle():
            prog = self._current_program()
            if prog is not None:
                if prog.is_dry:
                    return PROGRAM_TYPE_DRYING
                if prog.program_type == "WD":
                    return PROGRAM_TYPE_WASH_AND_DRY
                status = cast(WashingMachineStatus, self.coordinator.data)
                if (
                    status.dry_target is not None
                    and status.dry_target != WasherDryerDryTarget.NO_DRY
                ):
                    return PROGRAM_TYPE_WASH_AND_DRY
            return PROGRAM_TYPE_WASHING

        if self._current_option is not None:
            return self._current_option

        prog = self._current_program()
        if prog is not None:
            if prog.is_dry:
                return PROGRAM_TYPE_DRYING
            if prog.program_type == "WD":
                return PROGRAM_TYPE_WASH_AND_DRY
            status = cast(WashingMachineStatus, self.coordinator.data)
            if (
                status.dry_target is not None
                and status.dry_target != WasherDryerDryTarget.NO_DRY
            ):
                return PROGRAM_TYPE_WASH_AND_DRY
        return PROGRAM_TYPE_WASHING

    async def async_select_option(self, option: str) -> None:
        if option not in PROGRAM_TYPES:
            raise ValueError(f"Invalid program type: {option}")
        ensure_selection_editable(self.coordinator.hass, self.config_id)
        self._current_option = option
        self.async_write_ha_state()
        if self._program_select is not None and self._program_select.hass is not None:
            await self._program_select.async_update_for_program_type(option)
        elif self._dry_select is not None:
            self._dry_select.update_for_program_type(option)


class CandyWashDrySelect(CandyWashSelectBase):
    _attr_has_entity_name = True
    _attr_translation_key = "wash_dry_select"
    _attr_icon = "mdi:tumble-dryer"

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        config_entry: ConfigEntry,
        client: CandyClient,
        programs: list[WashingMachineWashProgram],
        type_select: CandyWashProgramTypeSelect | None,
    ) -> None:
        super().__init__(coordinator, config_entry, client, programs)
        self._type_select = type_select
        self._program_select: WashProgramSelect | None = None
        self._current_option: str | None = None
        self._selected_program: WashingMachineWashProgram | None = None

    def set_program_select(self, program_select: WashProgramSelect) -> None:
        self._program_select = program_select

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_DRY_SELECT.format(self.config_id)

    @property
    def available(self) -> bool:
        return super().available and self._machine_is_idle()

    def _active_program(self) -> WashingMachineWashProgram | None:
        if self._selected_program is not None:
            return self._selected_program
        if (
            self._program_select is not None
            and self._program_select.hass is not None
            and self._program_select.current_option is not None
        ):
            for p in self._programs:
                if self._program_name(p) == self._program_select.current_option:
                    return p
        return self._current_program()

    def _active_program_type(self) -> str:
        if self._type_select is not None:
            return self._type_select.current_option
        prog = self._active_program()
        if prog is not None:
            if prog.is_dry:
                return PROGRAM_TYPE_DRYING
            if prog.is_wash_and_dry:
                return PROGRAM_TYPE_WASH_AND_DRY
        return PROGRAM_TYPE_WASHING

    @property
    def options(self) -> list[str]:
        current_type = self._active_program_type()
        if current_type == PROGRAM_TYPE_WASHING:
            return [DRY_TARGET_NO_DRY]
        prog = self._active_program()
        if prog is not None and not prog.dry_supported:
            return [DRY_TARGET_NO_DRY]
        return list(DRY_TARGET_OPTIONS_ONLY_DRY)

    @property
    def current_option(self) -> str | None:
        opts = self.options
        interface_type = self.config_entry.data.get(CONF_KEY_INTERFACE_TYPE, "")
        if not self._machine_is_idle():
            status = cast(WashingMachineStatus, self.coordinator.data)
            if (
                status.dry_target is not None
                and status.dry_target != WasherDryerDryTarget.COOLDOWN
            ):
                target_label = dry_target_label_for_interface(
                    status.dry_target.code, interface_type
                )
                if target_label in opts:
                    return target_label
            return (
                DRY_TARGET_NO_DRY
                if DRY_TARGET_NO_DRY in opts
                else (opts[0] if opts else None)
            )

        if self._current_option is not None and self._current_option in opts:
            return self._current_option

        status = cast(WashingMachineStatus, self.coordinator.data)
        if status.dry_target is not None and status.dry_target not in (
            WasherDryerDryTarget.COOLDOWN,
            WasherDryerDryTarget.NO_DRY,
        ):
            target_label = dry_target_label_for_interface(
                status.dry_target.code, interface_type
            )
            if target_label in opts:
                return target_label

        current_type = self._active_program_type()
        if current_type not in (PROGRAM_TYPE_WASH_AND_DRY, PROGRAM_TYPE_DRYING):
            return DRY_TARGET_NO_DRY
        if DRY_TARGET_CUPBOARD_DRY in opts:
            return DRY_TARGET_CUPBOARD_DRY
        return opts[0] if opts else None

    async def async_select_option(self, option: str) -> None:
        if option not in self.options:
            raise ValueError(f"Invalid dry target: {option}")
        ensure_selection_editable(self.coordinator.hass, self.config_id)
        self._current_option = option
        self.async_write_ha_state()

    def update_for_program(self, program: WashingMachineWashProgram | None) -> None:
        self._selected_program = program
        opts = self.options
        if self._current_option not in opts:
            if DRY_TARGET_CUPBOARD_DRY in opts:
                self._current_option = DRY_TARGET_CUPBOARD_DRY
            else:
                self._current_option = DRY_TARGET_NO_DRY
        _publish_linked(self)

    def update_for_program_type(self, program_type: str) -> None:
        opts = self.options
        if program_type == PROGRAM_TYPE_WASHING:
            self._current_option = DRY_TARGET_NO_DRY
        elif program_type in (PROGRAM_TYPE_WASH_AND_DRY, PROGRAM_TYPE_DRYING):
            if (
                self._current_option is None
                or self._current_option == DRY_TARGET_NO_DRY
                or self._current_option not in opts
            ):
                self._current_option = (
                    DRY_TARGET_CUPBOARD_DRY
                    if DRY_TARGET_CUPBOARD_DRY in opts
                    else opts[0]
                )
        else:
            raise ValueError("Invalid program type")
        _publish_linked(self)


class WashProgramSelect(CandyWashSelectBase):
    _attr_translation_key = "wash_program_select"

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        config_entry: ConfigEntry,
        client: CandyClient,
        programs: list[WashingMachineWashProgram],
        temp_select: WashTempSelect,
        spin_select: WashSpinSelect,
        soil_select: WashSoilSelect,
        description_sensor: CandyWashProgramDescriptionSensor,
        nfc_entries: list[tuple[DownloadableProgram, WashingMachineWashProgram]],
        type_select: CandyWashProgramTypeSelect | None,
        dry_select: CandyWashDrySelect | None,
    ) -> None:
        super().__init__(coordinator, config_entry, client, programs)
        self._temp_select = temp_select
        self._spin_select = spin_select
        self._soil_select = soil_select
        self._description_sensor = description_sensor
        self._nfc_entries = nfc_entries
        self._type_select = type_select
        self._dry_select = dry_select
        self._current_option: str | None = None
        self._last_applied_option: str | None = None

    def _nfc_enabled(self) -> bool:
        registry = er.async_get(self.hass)
        nfc_switch_id = registry.async_get_entity_id(
            "switch", DOMAIN, UNIQUE_ID_WASH_NFC_SWITCH.format(self.config_id)
        )
        if nfc_switch_id is None:
            return False
        state = self.hass.states.get(nfc_switch_id)
        return state is not None and state.state == "on"

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_PROGRAM_SELECT.format(self.config_id)

    @property
    def icon(self) -> str:
        return "mdi:washing-machine"

    @property
    def available(self) -> bool:
        return super().available and self._machine_is_idle()

    def _is_flangia_hidden(self, program: WashingMachineWashProgram) -> bool:
        interface_type = self.config_entry.data.get(CONF_KEY_INTERFACE_TYPE, "")
        return (
            is_dualtech(interface_type)
            and program.name.upper() in FLANGIA_PROGRAMS_TO_HIDE
        )

    @property
    def options(self) -> list[str]:
        lang = self.config_entry.data.get(
            CONF_KEY_PROGRAM_LANGUAGE, self.hass.config.language
        )
        current_type = (
            self._type_select.current_option
            if self._type_select is not None
            else PROGRAM_TYPE_WASHING
        )

        if current_type == PROGRAM_TYPE_DRYING:
            return [
                self._program_name(p)
                for p in self._programs
                if p.is_dry and not self._is_flangia_hidden(p)
            ]

        if current_type == PROGRAM_TYPE_WASH_AND_DRY:
            return [
                self._program_name(p)
                for p in self._programs
                if p.is_wash_and_dry
                and "autoclean" not in p.name.lower()
                and not self._is_flangia_hidden(p)
            ]

        standard = [
            self._program_name(p)
            for p in self._programs
            if p.is_wash
            and "autoclean" not in p.name.lower()
            and not self._is_flangia_hidden(p)
        ]
        if not self._nfc_enabled():
            return standard
        nfc = sorted(nfc.category_prefixed(lang) for nfc, _ in self._nfc_entries)
        return standard + nfc

    @property
    def current_option(self) -> str | None:
        if self._current_option is not None:
            if self._current_option in self.options:
                return self._current_option
            self._current_option = None
        prog = self._current_program()
        if prog is not None:
            name = self._program_name(prog)
            if name in self.options:
                return name
        opts = self.options
        return opts[0] if opts else None

    async def async_update_for_program_type(self, program_type: str) -> None:
        opts = self.options
        if opts and (self._current_option not in opts):
            await self.async_select_option(opts[0])
        else:
            self.async_write_ha_state()
        if self._dry_select is not None:
            self._dry_select.update_for_program_type(program_type)

    def _resolve(self, option: str | None) -> ProgramSelection:
        lang = self.config_entry.data.get(
            CONF_KEY_PROGRAM_LANGUAGE, self.hass.config.language
        )
        return resolve_program_label(option, lang, self._programs, self._nfc_entries)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        selection = self._resolve(self.current_option)
        if selection.ambiguity:
            return {"ambiguous_program": True}
        if has_drying_collision(selection.standard, self._programs):
            # A known PrCode resolves the display, not the outgoing PrNm.
            return {"start_blocked_reason": "ambiguous_drying_program"}
        if selection.recipe is not None:
            nfc, base = selection.recipe
            soil = nfc.resolve_soil_target(base)
            target = base.command_soil(soil, at_90=nfc.temperature == 90)
            if target != soil and target > base.max_soil_level:
                return None
            duration = base.duration_for_soil(target)
            if duration:
                return {"duration_minutes": duration}
        return None

    def _handle_coordinator_update(self) -> None:
        # A filter change can remove a selected downloadable program. Reset
        # its dependent controls before publishing the replacement selection.
        # Track the applied option separately: another entity may read
        # current_option and clear the invalid selection before this callback.
        if (
            uses_cbdo_profile(self.config_entry.data)
            and self._last_applied_option is not None
            and self._last_applied_option not in self.options
        ):
            self._current_option = self.current_option
            self._apply_selected_program(self._current_option)
        super()._handle_coordinator_update()

    async def async_select_option(self, option: str) -> None:
        ensure_selection_editable(self.coordinator.hass, self.config_id)
        self._current_option = option
        self._apply_selected_program(option, publish=True)

    def _apply_selected_program(
        self, option: str | None, *, publish: bool = False
    ) -> None:
        self._last_applied_option = option
        selection = self._resolve(option)
        if selection.recipe is not None:
            nfc_match, _ = selection.recipe
            self._temp_select.update_for_program(nfc_match)
            self._spin_select.update_for_program(None)
            self._soil_select.update_for_program(None)
            self._description_sensor.update_for_program(nfc_match)
            if self._dry_select is not None:
                self._dry_select.update_for_program(None)
        else:
            selected = selection.standard
            if selected is not None:
                self._temp_select.reset_for_standard_program(selected)
                self._spin_select.update_for_program(selected)
                self._soil_select.update_for_program(selected)
                self._description_sensor.reset_for_standard_program(selected)
                if self._dry_select is not None:
                    self._dry_select.update_for_program(selected)
            else:
                self._temp_select.update_for_program(None)
                self._spin_select.update_for_program(None)
                self._soil_select.update_for_program(None)
                self._description_sensor.reset_for_standard_program(None)
                if self._dry_select is not None:
                    self._dry_select.update_for_program(None)
        if publish:
            self.async_write_ha_state()
        for child in (
            self._temp_select,
            self._spin_select,
            self._soil_select,
            self._description_sensor,
        ):
            _publish_linked(child)


def reported_programs(
    status: WashingMachineStatus, programs: list[WashingMachineWashProgram]
) -> list[WashingMachineWashProgram]:
    """Only a matching code can distinguish rows sharing a dial position."""
    candidates = [p for p in programs if p.selector_position == status.program]
    if status.program_code is not None:
        exact = [p for p in candidates if p.pr_code == status.program_code]
        return exact or candidates
    return candidates


class CandyWashProgramDescriptionSensor(CoordinatorEntity, SensorEntity):
    """Read-only sensor showing the description of the selected downloadable program."""

    _attr_has_entity_name = True
    _attr_translation_key = "wash_program_description"
    _attr_should_poll = False
    _description: str | None = None

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        config_entry: ConfigEntry,
    ) -> None:
        super().__init__(coordinator)
        self.config_entry = config_entry
        self.config_id = config_entry.entry_id

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_PROGRAM_DESCRIPTION.format(self.config_id)

    @property
    def device_info(self) -> DeviceInfo:
        return wash_device_info(self.config_entry)

    @property
    def available(self) -> bool:
        return super().available and self._description is not None

    @property
    def native_value(self) -> str | None:
        return self._description

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._seed_from_coordinator()

    _observed: tuple[int, int | None, str | None] | None = None

    def _handle_coordinator_update(self) -> None:
        status = self.coordinator.data
        if isinstance(status, WashingMachineStatus):
            identity = (status.program, status.program_code, status.recipe_id)
            active = status.machine_state in {
                MachineState.RUNNING,
                MachineState.PAUSED,
                MachineState.DELAYED_START_PROGRAMMED,
            }
            if self._observed != identity or (active and self._preview):
                self._seed_from_coordinator()
        else:
            # Do not keep a stale description when a confirmed sample is lost.
            self._observed = None
            self._description = None
            self._preview = False
        super()._handle_coordinator_update()

    _preview = False

    def _seed_from_coordinator(self) -> None:
        if not isinstance(self.coordinator.data, WashingMachineStatus):
            return
        status = self.coordinator.data
        self._observed = (status.program, status.program_code, status.recipe_id)
        self._preview = False
        self._description = None
        lang = self.config_entry.data.get(CONF_KEY_PROGRAM_LANGUAGE, "en")
        if status.recipe_id and status.recipe_id != "0":
            dl_programs = load_downloadable_programs(
                self.config_entry.data.get(CONF_KEY_DOWNLOADABLE_PROGRAMS, [])
            )
            recipes = [
                p
                for p in dl_programs
                if status.recipe_id in (p.recipe_id, str(p.position))
            ]
            if recipes:
                if len(recipes) == 1:
                    self._description = self._truncate(recipes[0].description(lang))
                return
        programs = reported_programs(
            status,
            parse_wash_programs(self.config_entry.data.get(CONF_KEY_PROGRAMS, [])),
        )
        if len(programs) == 1:
            self._description = self._truncate(programs[0].localized_description(lang))

    @staticmethod
    def _truncate(value: str | None) -> str | None:
        return value[:255] if value else None

    def update_for_program(self, program: DownloadableProgram | None) -> None:
        self._preview = True
        lang = self.config_entry.data.get(CONF_KEY_PROGRAM_LANGUAGE, "en")
        raw = program.description(lang) if program is not None else None
        self._description = self._truncate(raw)

    def reset_for_standard_program(
        self, program: WashingMachineWashProgram | None
    ) -> None:
        if program is None:
            self._description = None
            return
        self._preview = True
        lang = self.config_entry.data.get(CONF_KEY_PROGRAM_LANGUAGE, "en")
        self._description = self._truncate(program.localized_description(lang))


class WashTempSelect(CandyWashSelectBase):
    _attr_translation_key = "wash_temp_select"
    _current_option: str | None = None
    _selected_program: WashingMachineWashProgram | None = None
    _nfc_active: bool = False
    _nfc_temp: int | None = (
        None  # fixed temperature for the active downloadable program
    )

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_TEMP_SELECT.format(self.config_id)

    @property
    def icon(self) -> str:
        return "mdi:thermometer"

    @property
    def available(self) -> bool:
        if self._nfc_active:
            return (
                super().available
                and self._machine_is_idle()
                and self._nfc_temp is not None
            )
        prog = self._active_program()
        return (
            super().available
            and self._machine_is_idle()
            and prog is not None
            and prog.max_temperature != 255
        )

    @property
    def options(self) -> list[str]:
        if self._nfc_active:
            return [str(self._nfc_temp)] if self._nfc_temp is not None else []
        prog = self._active_program()
        if prog is None or prog.max_temperature == 255:
            return []
        return [str(t) for t in _TEMP_STEPS if t <= prog.max_temperature]

    @property
    def current_option(self) -> str | None:
        if self._nfc_active:
            return str(self._nfc_temp) if self._nfc_temp is not None else None
        if self._current_option is not None:
            return self._current_option
        prog = self._active_program()
        if prog is None or prog.max_temperature == 255:
            return None
        status = cast(WashingMachineStatus, self.coordinator.data)
        return str(status.temp)

    def update_for_program(self, program: DownloadableProgram | None) -> None:
        self._nfc_active = True
        self._selected_program = None
        self._current_option = None
        self._nfc_temp = program.temperature if program is not None else None

    def reset_for_standard_program(self, program: WashingMachineWashProgram) -> None:
        self._nfc_active = False
        self._nfc_temp = None
        self._selected_program = program
        self._current_option = str(program.default_temperature)

    def _active_program(self) -> WashingMachineWashProgram | None:
        if self._selected_program is not None:
            return self._selected_program
        return self._current_program()

    async def async_select_option(self, option: str) -> None:
        if self._nfc_active:
            return
        ensure_selection_editable(self.coordinator.hass, self.config_id)
        self._current_option = option
        self.async_write_ha_state()


class WashSpinSelect(CandyWashSelectBase):
    _attr_translation_key = "wash_spin_select"
    _current_option: str | None = None
    _selected_program: WashingMachineWashProgram | None = None
    _nfc_active: bool = False

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        config_entry: ConfigEntry,
        client: CandyClient,
        programs: list[WashingMachineWashProgram],
    ) -> None:
        super().__init__(coordinator, config_entry, client, programs)
        valid_max_spins = [
            p.max_spin_speed for p in programs if p.max_spin_speed not in (0, 255)
        ]
        appliance_max = max(valid_max_spins, default=1400)
        catalog_spins = {
            s
            for p in programs
            for s in (p.default_spin_speed, p.max_spin_speed)
            if s not in (0, 255) and s <= appliance_max
        }
        special_catalog_spins = {s for s in catalog_spins if s % 200 != 0}
        base_steps = {s for s in _BASE_EVEN_SPIN_STEPS if s <= appliance_max}
        self._appliance_spin_steps: list[int] = sorted(
            base_steps | special_catalog_spins
        )

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_SPIN_SELECT.format(self.config_id)

    @property
    def icon(self) -> str:
        return "mdi:rotate-right"

    @property
    def available(self) -> bool:
        if self._nfc_active:
            return False
        prog = self._active_program()
        return (
            super().available
            and self._machine_is_idle()
            and prog is not None
            and prog.max_spin_speed != 255
        )

    @property
    def options(self) -> list[str]:
        prog = self._active_program()
        if prog is None or prog.max_spin_speed == 255:
            return []
        return [str(s) for s in self._appliance_spin_steps if s <= prog.max_spin_speed]

    @property
    def current_option(self) -> str | None:
        if self._current_option is not None:
            return self._current_option
        prog = self._active_program()
        if prog is None or prog.max_spin_speed == 255:
            return None
        status = cast(WashingMachineStatus, self.coordinator.data)
        return str(status.spin_speed)

    def update_for_program(self, program: WashingMachineWashProgram | None) -> None:
        self._nfc_active = program is None
        self._selected_program = program
        self._current_option = (
            str(program.default_spin_speed) if program is not None else None
        )

    def _active_program(self) -> WashingMachineWashProgram | None:
        if self._selected_program is not None:
            return self._selected_program
        return self._current_program()

    async def async_select_option(self, option: str) -> None:
        ensure_selection_editable(self.coordinator.hass, self.config_id)
        self._current_option = option
        self.async_write_ha_state()


class WashSoilSelect(CandyWashSelectBase):
    _attr_translation_key = "wash_soil_select"
    _current_option: str | None = None
    _selected_program: WashingMachineWashProgram | None = None
    _nfc_active: bool = False

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_SOIL_SELECT.format(self.config_id)

    @property
    def icon(self) -> str:
        return "mdi:water-opacity"

    @property
    def available(self) -> bool:
        if self._nfc_active:
            return False
        prog = self._active_program()
        if prog is None:
            return False
        return super().available and self._machine_is_idle() and prog.soil_adjustable

    @property
    def options(self) -> list[str]:
        prog = self._active_program()
        if prog is None or not prog.soil_adjustable:
            return []
        return [
            label
            for level, label in SOIL_LABELS.items()
            if prog.min_soil_level <= level <= prog.max_soil_level
        ]

    @property
    def current_option(self) -> str | None:
        if self._current_option is not None:
            return self._current_option
        prog = self._active_program()
        if prog is None or not prog.soil_adjustable:
            return None
        status = cast(WashingMachineStatus, self.coordinator.data)
        if (
            status.soil_level is not None
            and prog.min_soil_level <= status.soil_level <= prog.max_soil_level
        ):
            return SOIL_LABELS.get(status.soil_level)
        return SOIL_LABELS.get(prog.default_soil_level)

    def update_for_program(self, program: WashingMachineWashProgram | None) -> None:
        self._nfc_active = program is None
        self._selected_program = program
        if program is not None and program.soil_adjustable:
            self._current_option = SOIL_LABELS.get(program.default_soil_level)
        else:
            self._current_option = None

    def _active_program(self) -> WashingMachineWashProgram | None:
        if self._selected_program is not None:
            return self._selected_program
        return self._current_program()

    async def async_select_option(self, option: str) -> None:
        if option not in self.options:
            raise ValueError("Invalid soil level")
        ensure_selection_editable(self.coordinator.hass, self.config_id)
        self._current_option = option
        self.async_write_ha_state()
