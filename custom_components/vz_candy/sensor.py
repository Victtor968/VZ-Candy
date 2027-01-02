from collections.abc import Mapping
import contextlib
import datetime as dt
from math import isclose
from typing import Any, cast

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    EVENT_STATE_CHANGED,
    PERCENTAGE,
    EntityCategory,
    UnitOfFrequency,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.typing import StateType
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import DurationConverter

from .client import (
    DownloadableProgram,
    WashingMachineStatus,
    WashingMachineWashProgram,
    load_downloadable_programs,
    parse_wash_programs,
)
from .client.model import (
    MachineState,
    WasherDryerDryTarget,
    WashingMachineStatistics,
    confirmed_error_code,
    valid_error_code,
)
from .const import (
    CONF_KEY_DOWNLOADABLE_PROGRAMS,
    CONF_KEY_INTERFACE_TYPE,
    CONF_KEY_MODE,
    CONF_KEY_PROGRAM_LANGUAGE,
    CONF_KEY_PROGRAMS,
    DATA_KEY_COORDINATOR,
    DATA_KEY_STATS_COORDINATOR,
    DATA_KEY_WRITE_PENDING,
    DOMAIN,
    DRY_TARGET_DURATIONS,
    MODE_FULL_CONTROL,
    SOIL_LABELS,
    SOIL_LABELS_REVERSE,
    SPECIAL_49_COMBINED_MINUTES,
    STEAM_DURATION_OFFSETS,
    SUGGESTED_AREA_BATHROOM,
    UNIQUE_ID_WASH_CYCLE_CAPACITY,
    UNIQUE_ID_WASH_CYCLE_STATUS,
    UNIQUE_ID_WASH_DELAY,
    UNIQUE_ID_WASH_DELAY_NUMBER,
    UNIQUE_ID_WASH_DRY_SELECT,
    UNIQUE_ID_WASH_DRY_TARGET,
    UNIQUE_ID_WASH_DRY_TOTAL_CYCLES,
    UNIQUE_ID_WASH_ERROR,
    UNIQUE_ID_WASH_ESTIMATED_DURATION,
    UNIQUE_ID_WASH_FILL_PERCENT,
    UNIQUE_ID_WASH_LIQUID_DETERGENT,
    UNIQUE_ID_WASH_MOTOR_FREQ,
    UNIQUE_ID_WASH_NTC_DRUM,
    UNIQUE_ID_WASH_NTC_WATER,
    UNIQUE_ID_WASH_POWDER_DETERGENT,
    UNIQUE_ID_WASH_PROGRAM,
    UNIQUE_ID_WASH_PROGRAM_DESCRIPTION,
    UNIQUE_ID_WASH_PROGRAM_SELECT,
    UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT,
    UNIQUE_ID_WASH_REMAINING_TIME,
    UNIQUE_ID_WASH_SCHEDULED_FINISH,
    UNIQUE_ID_WASH_SCHEDULED_START,
    UNIQUE_ID_WASH_SOIL_LEVEL,
    UNIQUE_ID_WASH_SOIL_SELECT,
    UNIQUE_ID_WASH_SPIN_SPEED,
    UNIQUE_ID_WASH_STEAM_SWITCH,
    UNIQUE_ID_WASH_TEMP_SELECT,
    UNIQUE_ID_WASH_TEMPERATURE,
    UNIQUE_ID_WASH_TOTAL_CYCLES,
    UNIQUE_ID_WASHER_DRYER,
    WASH_OPTION_DURATION_DELTAS_REDUCED,
    WASH_OPTION_DURATION_DELTAS_STANDARD,
    WASH_OPTIONS,
)
from .helpers import device_info_for, dry_target_label_for_interface, wash_device_name
from .model_profiles import (
    CBDO485TWME_PROFILE,
    WasherModelProfile,
    uses_cbdo_profile,
    washer_model_profile,
)
from .select import program_description, reported_programs
from .status_coordinator import CandyStatusCoordinator as CBDOCoordinator


def _move_legacy_description(registry: er.EntityRegistry, entry: ConfigEntry) -> None:
    """Preserve user choices when moving the old read-only select to sensor."""
    uid = UNIQUE_ID_WASH_PROGRAM_DESCRIPTION.format(entry.entry_id)
    old_id = registry.async_get_entity_id("select", DOMAIN, uid)
    if old_id is None or registry.async_get_entity_id("sensor", DOMAIN, uid):
        return
    old = registry.async_get(old_id)
    if old is None or old.config_entry_id != entry.entry_id:
        return
    # HA forbids changing the domain in place. Create and configure the new
    # registry entry first. Never overwrite an existing sensor or its settings.
    new = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        uid,
        config_entry=entry,
        suggested_object_id=old_id.partition(".")[2],
        disabled_by=old.disabled_by,
        hidden_by=old.hidden_by,
        device_id=old.device_id,
    )
    registry.async_update_entity(
        new.entity_id,
        name=old.name,
        icon=old.icon,
        area_id=old.area_id,
        labels=set(old.labels),
        aliases=list(old.aliases),
        categories=dict(old.categories),
    )
    registry.async_remove(old_id)


async def async_setup_entry(
    hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities
):
    """Set up the Candy sensors from config entry."""

    config_id = config_entry.entry_id
    coordinator = hass.data[DOMAIN][config_id][DATA_KEY_COORDINATOR]

    if isinstance(coordinator.data, WashingMachineStatus):
        status = coordinator.data
        programs = parse_wash_programs(config_entry.data.get(CONF_KEY_PROGRAMS, []))
        dl_programs = load_downloadable_programs(
            config_entry.data.get(CONF_KEY_DOWNLOADABLE_PROGRAMS, [])
        )
        entities: list[SensorEntity] = [
            CandyWashingMachineSensor(coordinator, config_entry),
            CandyWashProgramSensor(coordinator, config_entry, programs, dl_programs),
            CandyWashCycleStatusSensor(coordinator, config_entry),
            CandyWashRemainingTimeSensor(coordinator, config_entry),
            CandyWashTemperatureSensor(coordinator, config_entry),
            CandyWashSpinSpeedSensor(coordinator, config_entry),
            CandyWashErrorSensor(coordinator, config_entry),
            CandyWashDelaySensor(coordinator, config_entry),
        ]
        registry = er.async_get(hass)

        def _was_registered(unique_id_template: str) -> bool:
            return (
                registry.async_get_entity_id(
                    "sensor", DOMAIN, unique_id_template.format(config_id)
                )
                is not None
            )

        if status.fill_percent is not None or _was_registered(
            UNIQUE_ID_WASH_FILL_PERCENT
        ):
            entities.append(CandyWashFillPercentSensor(coordinator, config_entry))
        if config_entry.data.get(
            CONF_KEY_MODE
        ) == MODE_FULL_CONTROL and uses_cbdo_profile(config_entry.data):
            _move_legacy_description(registry, config_entry)
            entities.append(program_description(hass, coordinator, config_entry))
        if status.ntc_water is not None or _was_registered(UNIQUE_ID_WASH_NTC_WATER):
            entities.append(CandyWashNtcWaterSensor(coordinator, config_entry))
        if status.ntc_drum is not None or _was_registered(UNIQUE_ID_WASH_NTC_DRUM):
            entities.append(CandyWashNtcDrumSensor(coordinator, config_entry))
        if status.motor_speed_freq is not None or _was_registered(
            UNIQUE_ID_WASH_MOTOR_FREQ
        ):
            entities.append(CandyWashMotorFreqSensor(coordinator, config_entry))
        if status.soil_level is not None or _was_registered(UNIQUE_ID_WASH_SOIL_LEVEL):
            entities.append(CandyWashSoilLevelSensor(coordinator, config_entry))
        entities.append(CandyWashDryTargetSensor(coordinator, config_entry))
        if programs:
            entities.append(
                CandyWashEstimatedDurationSensor(coordinator, config_entry, programs)
            )
            if any(p.liquid_detergent_dose is not None for p in programs):
                entities.append(
                    CandyWashLiquidDetergentSensor(coordinator, config_entry, programs)
                )
            if any(p.powder_detergent_dose is not None for p in programs):
                entities.append(
                    CandyWashPowderDetergentSensor(coordinator, config_entry, programs)
                )
            entities.append(
                CandyWashCycleCapacitySensor(coordinator, config_entry, programs)
            )
        entities.append(CandyWashScheduledFinishSensor(coordinator, config_entry))
        if programs:
            entities.append(CandyWashScheduledStartSensor(coordinator, config_entry))
        stats_coordinator = hass.data[DOMAIN][config_id].get(DATA_KEY_STATS_COORDINATOR)
        if stats_coordinator is not None:
            entities.append(CandyWashTotalCyclesSensor(stats_coordinator, config_entry))
            entities.append(
                CandyWashTotalDryingCyclesSensor(stats_coordinator, config_entry)
            )
        async_add_entities(entities)


class CandyBaseSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: DataUpdateCoordinator, config_entry: ConfigEntry):
        super().__init__(coordinator)
        self.config_entry = config_entry
        self.config_id = config_entry.entry_id

    @property
    def _washer_profile(self) -> WasherModelProfile:
        return washer_model_profile(self.config_entry.data)

    @property
    def _washer_interface(self) -> str:
        """Use the verified interface for opt-in local CBDO telemetry as well."""
        return self._washer_profile.interface_type or self.config_entry.data.get(
            CONF_KEY_INTERFACE_TYPE, ""
        )

    def _track_dependency(self, domain: str, unique_id: str) -> None:
        """Watch a control that can be registered or renamed after this sensor."""
        registry = er.async_get(self.hass)
        prefix = f"{domain}."

        @callback
        def matches_dependency(data: EventStateChangedData) -> bool:
            entity_id = data["entity_id"]
            return entity_id.startswith(
                prefix
            ) and entity_id == registry.async_get_entity_id(domain, DOMAIN, unique_id)

        @callback
        def refresh_sensor(_event: Event[EventStateChangedData]) -> None:
            self.async_write_ha_state()

        self.async_on_remove(
            self.hass.bus.async_listen(
                EVENT_STATE_CHANGED, refresh_sensor, event_filter=matches_dependency
            )
        )

    @property
    def device_info(self) -> DeviceInfo:
        return device_info_for(
            self.config_entry,
            wash_device_name(self.config_entry),
            SUGGESTED_AREA_BATHROOM,
        )


class CandyWashingMachineSensor(CandyBaseSensor):
    _attr_translation_key = "washing_machine"
    _attr_name = None
    _unrecorded_attributes = frozenset({"last_successful_read"})

    def __init__(self, coordinator: DataUpdateCoordinator, config_entry: ConfigEntry):
        super().__init__(coordinator, config_entry)
        self._attr_translation_key = "washer_dryer"

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASHER_DRYER.format(self.config_id)

    @property
    def _command_pending(self) -> bool:
        # A statistics read holds one slot. A queued Stop holds another.
        slots = self.hass.data[DOMAIN][self.config_id].get(DATA_KEY_WRITE_PENDING, 0)
        return slots > int(getattr(self.coordinator, "statistics_pending", False))

    @property
    def native_value(self) -> StateType:
        if self._command_pending:
            return "Sending command"
        status = cast(WashingMachineStatus, self.coordinator.data)
        return str(status.machine_state)

    @property
    def icon(self) -> str:
        return "mdi:washing-machine"

    @property
    def extra_state_attributes(self) -> Mapping[str, Any]:
        status = cast(WashingMachineStatus, self.coordinator.data)

        last_read = getattr(self.coordinator, "last_successful_read", None)
        statistics_pending = getattr(self.coordinator, "statistics_pending", False)
        command_pending = self._command_pending
        attributes: dict[str, Any] = {
            "program": status.program,
            "temperature": status.temp,
            "spin_speed": status.spin_speed,
            "remaining_minutes": status.remaining_minutes
            if status.machine_state in [MachineState.RUNNING, MachineState.PAUSED]
            else 0,
            "remote_control": status.remote_control,
            "last_successful_read": last_read.isoformat() if last_read else None,
            "telemetry_confirmed": not command_pending
            and getattr(self.coordinator, "status_fresh", False),
            "statistics_pending": statistics_pending,
            "command_pending": command_pending,
        }

        if status.fill_percent is not None and 0 <= status.fill_percent <= 100:
            attributes["fill_percent"] = status.fill_percent

        if status.program_code is not None:
            attributes["program_code"] = status.program_code

        return attributes


class CandyWashDryTargetSensor(CandyBaseSensor):
    """Target drying preset reported by washer-dryer."""

    _attr_has_entity_name = True
    _attr_translation_key = "wash_dry_target"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [target.label for target in WasherDryerDryTarget]

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_DRY_TARGET.format(self.config_id)

    @property
    def native_value(self) -> StateType:
        if self.coordinator.data is None:
            return None
        status = cast(WashingMachineStatus, self.coordinator.data)
        if status.dry_target is None:
            return None
        return dry_target_label_for_interface(
            status.dry_target.code, self._washer_interface
        )

    @property
    def icon(self) -> str:
        return "mdi:tumble-dryer"


class CandyWashProgramSensor(CandyBaseSensor):
    _attr_translation_key = "wash_program"

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        config_entry: ConfigEntry,
        programs: list[WashingMachineWashProgram],
        dl_programs: list[DownloadableProgram],
    ) -> None:
        super().__init__(coordinator, config_entry)
        self._programs = programs
        self._dl_programs = dl_programs

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_PROGRAM.format(self.config_id)

    def _matches(
        self, status: WashingMachineStatus
    ) -> list[WashingMachineWashProgram] | list[DownloadableProgram]:
        if status.recipe_id and status.recipe_id != "0":
            recipes = [
                p
                for p in self._dl_programs
                if status.recipe_id in (p.recipe_id, str(p.position))
            ]
            if recipes:
                return recipes
        return reported_programs(status, self._programs) or [
            p for p in self._dl_programs if p.position == status.program
        ]

    @property
    def native_value(self) -> StateType:
        status = cast(WashingMachineStatus, self.coordinator.data)
        matches = self._matches(status)
        if len(matches) != 1:
            return status.program
        lang = self.config_entry.data.get(
            CONF_KEY_PROGRAM_LANGUAGE, self.hass.config.language
        )
        program = matches[0]
        if isinstance(program, DownloadableProgram):
            return program.display_name(lang)
        return program.localized_name(lang)

    @property
    def extra_state_attributes(self) -> Mapping[str, Any]:
        status = cast(WashingMachineStatus, self.coordinator.data)
        attrs: dict[str, Any] = {}
        if status.program_code is not None:
            attrs["program_code"] = status.program_code
        if status.recipe_id and status.recipe_id != "0":
            attrs["recipe_id"] = status.recipe_id
        if len(self._matches(status)) > 1:
            attrs["ambiguous_program"] = True
        return attrs

    @property
    def icon(self) -> str:
        return "mdi:washing-machine"


class CandyWashCycleStatusSensor(CandyBaseSensor):
    _attr_translation_key = "wash_cycle_status"

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_CYCLE_STATUS.format(self.config_id)

    @property
    def native_value(self) -> StateType:
        status = cast(WashingMachineStatus, self.coordinator.data)
        return str(status.program_state)

    @property
    def extra_state_attributes(self) -> Mapping[str, Any]:
        status = cast(WashingMachineStatus | None, self.coordinator.data)
        if status is None:
            return {"physical_phase_reliable": False}
        # This model reported PrPh=2 (Wash) during confirmed physical
        # centrifugation. Keep the vendor's state for existing automations,
        # but distinguish it from a physically verified phase.
        attrs: dict[str, Any] = {
            "firmware_phase_code": status.program_state.code,
            "physical_phase_reliable": False,
        }
        if isinstance(self.coordinator, CBDOCoordinator) and (
            phase := self.coordinator.interpreted_phase
        ):
            attrs["interpreted_phase"] = phase
        return attrs

    @property
    def icon(self) -> str:
        return "mdi:washing-machine"


class CandyWashRemainingTimeSensor(CandyBaseSensor):
    _attr_translation_key = "wash_remaining_time"

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_REMAINING_TIME.format(self.config_id)

    @property
    def native_value(self) -> StateType:
        status = cast(WashingMachineStatus, self.coordinator.data)
        if status.machine_state in [MachineState.RUNNING, MachineState.PAUSED]:
            return status.remaining_minutes
        return 0

    @property
    def native_unit_of_measurement(self) -> str:
        return UnitOfTime.MINUTES

    @property
    def device_class(self) -> SensorDeviceClass:
        return SensorDeviceClass.DURATION

    @property
    def icon(self) -> str:
        return "mdi:progress-clock"


class CandyWashTemperatureSensor(CandyBaseSensor):
    """Set temperature selected on the washing machine."""

    _attr_translation_key = "wash_temperature"

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_TEMPERATURE.format(self.config_id)

    @property
    def native_value(self) -> StateType:
        return cast(WashingMachineStatus, self.coordinator.data).temp

    @property
    def native_unit_of_measurement(self) -> str:
        return UnitOfTemperature.CELSIUS

    @property
    def device_class(self) -> SensorDeviceClass:
        return SensorDeviceClass.TEMPERATURE

    @property
    def icon(self) -> str:
        return "mdi:thermometer"


class CandyWashSpinSpeedSensor(CandyBaseSensor):
    """Spin speed selected on the washing machine."""

    _attr_translation_key = "wash_spin_speed"

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_SPIN_SPEED.format(self.config_id)

    @property
    def native_value(self) -> StateType:
        return cast(WashingMachineStatus, self.coordinator.data).spin_speed

    @property
    def native_unit_of_measurement(self) -> str:
        return "rpm"

    @property
    def icon(self) -> str:
        return "mdi:rotate-right"


class CandyWashFillPercentSensor(CandyBaseSensor):
    """Water fill level in the drum (0-100%)."""

    _attr_translation_key = "wash_fill_level"

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_FILL_PERCENT.format(self.config_id)

    @property
    def native_value(self) -> StateType:
        value = cast(WashingMachineStatus, self.coordinator.data).fill_percent
        return value if value is not None and 0 <= value <= 100 else None

    @property
    def native_unit_of_measurement(self) -> str:
        return PERCENTAGE

    @property
    def icon(self) -> str:
        return "mdi:water-percent"


class CandyWashErrorSensor(CandyBaseSensor, RestoreSensor):
    """Error code reported by the washing machine (0 = no error)."""

    _attr_translation_key = "wash_error_code"
    _restored_state: int | None = None
    _last_reported: int | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_sensor_data()) is not None:
            self._restored_state = valid_error_code(last.native_value)
        self._last_reported = confirmed_error_code(self.coordinator.data)

    @callback
    def _handle_coordinator_update(self) -> None:
        # A partial report must never resurrect an older startup fault.
        if (code := confirmed_error_code(self.coordinator.data)) is not None:
            self._last_reported = code
        if self._last_reported is not None:
            self._restored_state = self._last_reported
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        return super().available or self._restored_state is not None

    @property
    def entity_category(self) -> EntityCategory:
        return EntityCategory.DIAGNOSTIC

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_ERROR.format(self.config_id)

    @property
    def native_value(self) -> StateType:
        if self.coordinator.data is not None and self._last_reported is not None:
            return self._last_reported
        return self._restored_state

    @property
    def extra_state_attributes(self) -> Mapping[str, Any]:
        attrs: dict[str, Any] = {}
        value = self.native_value
        if value in self._washer_profile.unverified_error_codes:
            # Observed in normal cycles, but the vendor meaning is undocumented.
            # Preserve the raw numeric code; never treat it as a cleared fault.
            attrs["firmware_code_interpretation"] = "unknown"
        if (
            value is not None
            and self.coordinator.data is not None
            and (
                confirmed_error_code(self.coordinator.data) is None
                or not cast(CBDOCoordinator, self.coordinator).status_confirmed
            )
        ):
            attrs["error_code_source"] = "cached"
        return attrs

    @property
    def icon(self) -> str:
        return "mdi:alert-circle-outline"


class CandyWashDelaySensor(CandyBaseSensor):
    """Delay start value set on the washing machine."""

    _attr_translation_key = "wash_delay_start"

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_DELAY.format(self.config_id)

    @property
    def native_value(self) -> StateType:
        return cast(WashingMachineStatus, self.coordinator.data).delay_value

    @property
    def native_unit_of_measurement(self) -> str:
        return UnitOfTime.MINUTES

    @property
    def device_class(self) -> SensorDeviceClass:
        return SensorDeviceClass.DURATION

    @property
    def icon(self) -> str:
        return "mdi:timer-sand"


class CandyWashNtcWaterSensor(CandyBaseSensor):
    """Raw NTC water temperature sensor reading."""

    _attr_translation_key = "wash_ntc_water"

    @property
    def entity_category(self) -> EntityCategory:
        return EntityCategory.DIAGNOSTIC

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_NTC_WATER.format(self.config_id)

    @property
    def native_value(self) -> StateType:
        return cast(WashingMachineStatus, self.coordinator.data).ntc_water

    @property
    def icon(self) -> str:
        return "mdi:thermometer-water"


class CandyWashNtcDrumSensor(CandyBaseSensor):
    """Raw NTC drum temperature sensor reading."""

    _attr_translation_key = "wash_ntc_drum"

    @property
    def entity_category(self) -> EntityCategory:
        return EntityCategory.DIAGNOSTIC

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_NTC_DRUM.format(self.config_id)

    @property
    def native_value(self) -> StateType:
        return cast(WashingMachineStatus, self.coordinator.data).ntc_drum

    @property
    def icon(self) -> str:
        return "mdi:thermometer"


class CandyWashMotorFreqSensor(CandyBaseSensor):
    """Motor APS frequency reported by the washing machine."""

    _attr_translation_key = "wash_motor_frequency"

    @property
    def entity_category(self) -> EntityCategory:
        return EntityCategory.DIAGNOSTIC

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_MOTOR_FREQ.format(self.config_id)

    @property
    def native_value(self) -> StateType:
        return cast(WashingMachineStatus, self.coordinator.data).motor_speed_freq

    @property
    def native_unit_of_measurement(self) -> str:
        return UnitOfFrequency.HERTZ

    @property
    def device_class(self) -> SensorDeviceClass:
        return SensorDeviceClass.FREQUENCY

    @property
    def icon(self) -> str:
        return "mdi:sine-wave"


class CandyWashSoilLevelSensor(CandyBaseSensor):
    """Current stain level reported by the washing machine."""

    _attr_translation_key = "wash_soil_level"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(SOIL_LABELS.values())

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_SOIL_LEVEL.format(self.config_id)

    @property
    def native_value(self) -> StateType:
        level = cast(WashingMachineStatus, self.coordinator.data).soil_level
        return SOIL_LABELS.get(level) if level is not None else None

    @property
    def icon(self) -> str:
        return "mdi:water-opacity"


class CandyWashTotalCyclesSensor(CandyBaseSensor, RestoreSensor):
    """Total number of wash cycles completed by the washing machine."""

    _attr_translation_key = "wash_total_cycles"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    @property
    def entity_category(self) -> EntityCategory:
        return EntityCategory.DIAGNOSTIC

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_TOTAL_CYCLES.format(self.config_id)

    @property
    def native_value(self) -> StateType:
        if self.coordinator.data is not None:
            return cast(WashingMachineStatistics, self.coordinator.data).total_cycles
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if (
            self._washer_profile.strict_legacy_statistics_prepare
            and getattr(self.coordinator, "statistics_prepare_rejected", False) is True
        ):
            return {
                "statistics_status": (
                    "firmware_rejected_cached"
                    if self.native_value is not None
                    else "firmware_rejected"
                )
            }
        if getattr(self.coordinator, "statistics_stale", False) and not getattr(
            self.coordinator, "partial_read", False
        ):
            return {
                "statistics_status": "cached"
                if self.native_value is not None
                else "unknown"
            }
        return {}

    @property
    def icon(self) -> str:
        return "mdi:counter"


class CandyWashTotalDryingCyclesSensor(CandyBaseSensor, RestoreSensor):
    """Total number of drying cycles completed by the washer-dryer."""

    _attr_has_entity_name = True
    _attr_translation_key = "wash_dry_total_cycles"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    @property
    def entity_category(self) -> EntityCategory:
        return EntityCategory.DIAGNOSTIC

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_DRY_TOTAL_CYCLES.format(self.config_id)

    @property
    def native_value(self) -> StateType:
        if self.coordinator.data is not None:
            return cast(
                WashingMachineStatistics, self.coordinator.data
            ).total_drying_cycles
        return None

    @property
    def icon(self) -> str:
        return "mdi:tumble-dryer"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs: dict[str, Any] = {}
        if self.coordinator.data is not None:
            stats = cast(WashingMachineStatistics, self.coordinator.data)
            attrs.update(
                cotton_cycles=stats.drying_cotton_cycles,
                synthetic_cycles=stats.drying_synthetic_cycles,
            )
        if (
            self._washer_profile.strict_legacy_statistics_prepare
            and getattr(self.coordinator, "statistics_prepare_rejected", False) is True
        ):
            attrs["statistics_status"] = (
                "firmware_rejected_cached"
                if self.native_value is not None
                else "firmware_rejected"
            )
        elif getattr(self.coordinator, "statistics_stale", False):
            attrs["statistics_status"] = (
                "cached" if self.native_value is not None else "unknown"
            )
        return attrs


def _fixed_wash_minutes(program: WashingMachineWashProgram) -> int:
    """Use a consensus time when a fixed wash has no explicit default."""
    if program.default_duration:
        return program.default_duration
    # The CBDO repeats fixed times across all three soil slots. Some unused
    # catalog rows instead repeat 255, which is not an estimate.
    minutes = program.duration_soil_min
    if (
        0 < minutes < 255
        and minutes == program.duration_soil_medium == program.duration_soil_max
    ):
        return minutes
    return 0


class CandyWashEstimatedDurationSensor(CandyBaseSensor):
    """Estimated cycle duration based on the selected program and soil level."""

    _attr_translation_key = "wash_estimated_duration"

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        config_entry: ConfigEntry,
        programs: list[WashingMachineWashProgram],
    ) -> None:
        super().__init__(coordinator, config_entry)
        self._programs = programs

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        registry = er.async_get(self.hass)
        target_unique_ids = {
            UNIQUE_ID_WASH_PROGRAM_SELECT.format(self.config_id),
            UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT.format(self.config_id),
            UNIQUE_ID_WASH_DRY_SELECT.format(self.config_id),
            UNIQUE_ID_WASH_SOIL_SELECT.format(self.config_id),
            UNIQUE_ID_WASH_STEAM_SWITCH.format(self.config_id),
            UNIQUE_ID_WASH_TEMP_SELECT.format(self.config_id),
        }
        for _, _, uid_suffix, _ in WASH_OPTIONS:
            target_unique_ids.add(f"{self.config_id}-{uid_suffix}")

        @callback
        def _on_state_changed(event: Any) -> None:
            entity_id: str = event.data.get("entity_id", "")
            if not entity_id.startswith(("select.", "switch.")):
                return
            entry = registry.async_get(entity_id)
            if entry is not None and entry.config_entry_id == self.config_id:
                if entry.unique_id in target_unique_ids:
                    self.async_write_ha_state()

        self.async_on_remove(
            self.hass.bus.async_listen(EVENT_STATE_CHANGED, _on_state_changed)
        )

    def _steam_selected(self, registry: er.EntityRegistry) -> bool:
        eid = registry.async_get_entity_id(
            "switch", DOMAIN, UNIQUE_ID_WASH_STEAM_SWITCH.format(self.config_id)
        )
        state = self.hass.states.get(eid) if eid else None
        return state is not None and state.state == "on"

    def _is_option_selected(self, registry: er.EntityRegistry, uid_suffix: str) -> bool:
        eid = registry.async_get_entity_id(
            "switch", DOMAIN, f"{self.config_id}-{uid_suffix}"
        )
        state = self.hass.states.get(eid) if eid else None
        return state is not None and state.state == "on"

    def _at_90(
        self, registry: er.EntityRegistry, program: WashingMachineWashProgram
    ) -> bool:
        eid = registry.async_get_entity_id(
            "select", DOMAIN, UNIQUE_ID_WASH_TEMP_SELECT.format(self.config_id)
        )
        state = self.hass.states.get(eid) if eid else None
        if state is None or state.state in ("unavailable", "unknown"):
            return program.default_temperature == 90
        return state.state == "90"

    def _cycle_minutes(
        self,
        program: WashingMachineWashProgram,
        wash_minutes: int,
        dry_target: str | None,
    ) -> int:
        """Estimate the whole cycle before any selected option offsets."""
        if not dry_target:
            return wash_minutes
        if (
            self._washer_profile is CBDO485TWME_PROFILE
            and program.name == "SPECIAL_49"
            and program.selector_position == 1
            and program.selector_position_dry == 7
            and wash_minutes == 49
            and dry_target in SPECIAL_49_COMBINED_MINUTES
        ):
            return SPECIAL_49_COMBINED_MINUTES[dry_target]
        return wash_minutes + DRY_TARGET_DURATIONS.get(dry_target, 0)

    @property
    def available(self) -> bool:
        if not super().available or self.coordinator.data is None:
            return False
        status = cast(WashingMachineStatus, self.coordinator.data)
        return status.machine_state in (
            MachineState.IDLE,
            MachineState.DELAYED_START_SELECTION,
            MachineState.DELAYED_START_PROGRAMMED,
        )

    @property
    def native_value(self) -> StateType:
        status = cast(WashingMachineStatus | None, self.coordinator.data)
        if status is None:
            return None
        if status.machine_state == MachineState.DELAYED_START_PROGRAMMED:
            return status.remaining_minutes if status.remaining_minutes > 0 else None

        registry = er.async_get(self.hass)

        prog_eid = registry.async_get_entity_id(
            "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_SELECT.format(self.config_id)
        )
        prog_state = self.hass.states.get(prog_eid) if prog_eid else None
        if prog_state is not None and prog_state.state not in (
            "unavailable",
            "unknown",
        ):
            lang = self.config_entry.data.get(
                CONF_KEY_PROGRAM_LANGUAGE, self.hass.config.language
            )
            if prog_state.attributes.get("ambiguous_program"):
                return None
            matches = [
                p for p in self._programs if p.localized_name(lang) == prog_state.state
            ]
        else:
            matches = reported_programs(status, self._programs)

        # Different programs can share a translated name or a selector position.
        if len(matches) > 1:
            return None
        program = matches[0] if matches else None
        if program is None:
            if prog_state is not None and prog_state.state not in (
                "unavailable",
                "unknown",
            ):
                nfc_duration = prog_state.attributes.get("duration_minutes")
                if nfc_duration and int(nfc_duration) > 0:
                    return int(nfc_duration)
            return None

        dry_eid = registry.async_get_entity_id(
            "select", DOMAIN, UNIQUE_ID_WASH_DRY_SELECT.format(self.config_id)
        )
        dry_state = self.hass.states.get(dry_eid) if dry_eid else None
        dry_target = (
            dry_state.state
            if dry_state and dry_state.state not in ("unavailable", "unknown")
            else None
        )
        if dry_target is None and status.dry_target is not None:
            target_label = dry_target_label_for_interface(
                status.dry_target.code, self._washer_interface
            )
            if target_label in DRY_TARGET_DURATIONS:
                dry_target = target_label

        if program.is_dry:
            dry_duration = DRY_TARGET_DURATIONS.get(dry_target, 0) if dry_target else 0
            return (
                dry_duration
                if dry_duration > 0
                else (
                    program.default_duration if program.default_duration > 0 else None
                )
            )

        if program.soil_adjustable:
            soil_eid = registry.async_get_entity_id(
                "select", DOMAIN, UNIQUE_ID_WASH_SOIL_SELECT.format(self.config_id)
            )
            soil_state = self.hass.states.get(soil_eid) if soil_eid else None
            if soil_state is not None and soil_state.state not in (
                "unavailable",
                "unknown",
            ):
                soil = SOIL_LABELS_REVERSE.get(soil_state.state)
                if (
                    soil is None
                    or not program.min_soil_level <= soil <= program.max_soil_level
                ):
                    return None
            else:
                device_status = cast(WashingMachineStatus, self.coordinator.data)
                if (
                    device_status.soil_level is not None
                    and program.min_soil_level
                    <= device_status.soil_level
                    <= program.max_soil_level
                ):
                    soil = device_status.soil_level
                else:
                    soil = program.default_soil_level

            target = program.command_soil(soil, at_90=self._at_90(registry, program))
            if target != soil and target > program.max_soil_level:
                return None
            wash_minutes = program.duration_for_soil(target)
        else:
            wash_minutes = _fixed_wash_minutes(program)

        # A drying-only estimate would understate the finish of a combined cycle.
        if wash_minutes <= 0:
            return None
        minutes = self._cycle_minutes(program, wash_minutes, dry_target)
        if program.steam_type in STEAM_DURATION_OFFSETS and self._steam_selected(
            registry
        ):
            minutes += STEAM_DURATION_OFFSETS[program.steam_type]

        is_reduced = (
            program.steam_type in ("S", "R")
            or getattr(program, "dry_type", "") in ("S", "W")
            or program.pr_code == 4
        )
        deltas = (
            WASH_OPTION_DURATION_DELTAS_REDUCED
            if is_reduced
            else WASH_OPTION_DURATION_DELTAS_STANDARD
        )
        for bitmask, _, uid_suffix, _ in WASH_OPTIONS:
            if (program.available_options & bitmask) and self._is_option_selected(
                registry, uid_suffix
            ):
                minutes += deltas.get(uid_suffix, 0)

        return minutes

    @property
    def native_unit_of_measurement(self) -> str:
        return UnitOfTime.MINUTES

    @property
    def device_class(self) -> SensorDeviceClass:
        return SensorDeviceClass.DURATION

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_ESTIMATED_DURATION.format(self.config_id)

    @property
    def icon(self) -> str:
        return "mdi:timer-outline"


def _read_delay_minutes(hass, config_id) -> int | None:
    """Return the current delay in minutes from WashDelayNumber entity, falling back to coordinator data."""
    registry = er.async_get(hass)
    eid = registry.async_get_entity_id(
        "number", DOMAIN, UNIQUE_ID_WASH_DELAY_NUMBER.format(config_id)
    )
    state = hass.states.get(eid) if eid else None
    if state is not None and state.state not in ("unavailable", "unknown"):
        try:
            delay = float(state.state)
        except ValueError:
            return None
        return int(delay) if 0 <= delay <= 1380 and delay % 60 == 0 else None
    status = cast(
        WashingMachineStatus,
        hass.data[DOMAIN][config_id][DATA_KEY_COORDINATOR].data,
    )
    return status.delay_value or 0


class CandyWashScheduledStartSensor(CandyBaseSensor):
    """Preview a selected delay and show the start time once programmed."""

    _attr_translation_key = "wash_scheduled_start"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._track_dependency(
            "number", UNIQUE_ID_WASH_DELAY_NUMBER.format(self.config_id)
        )

    @property
    def available(self) -> bool:
        if not super().available or self.coordinator.data is None:
            return False
        status = cast(WashingMachineStatus, self.coordinator.data)
        if status.machine_state not in (
            MachineState.IDLE,
            MachineState.DELAYED_START_SELECTION,
            MachineState.DELAYED_START_PROGRAMMED,
        ):
            return False
        return self.native_value is not None

    @property
    def native_value(self) -> dt.datetime | None:
        coordinator = cast(CBDOCoordinator, self.coordinator)
        if coordinator.data is None:
            return None
        if coordinator.data.machine_state == MachineState.DELAYED_START_PROGRAMMED:
            return coordinator.wash_scheduled_start

        delay = _read_delay_minutes(self.hass, self.config_id)
        if delay is None or delay <= 0:
            return None
        return _safe_finish(dt_util.now(), delay)

    @property
    def device_class(self) -> SensorDeviceClass:
        return SensorDeviceClass.TIMESTAMP

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_SCHEDULED_START.format(self.config_id)

    @property
    def icon(self) -> str:
        return "mdi:clock-start"


def _safe_finish(start: dt.datetime, minutes: int) -> dt.datetime | None:
    """Add elapsed minutes in UTC, including across local clock changes."""
    try:
        return start.astimezone(dt.UTC) + dt.timedelta(minutes=minutes)
    except OverflowError:
        return None


class CandyWashScheduledFinishSensor(CandyBaseSensor):
    """Estimate the finish from the current program or the reported schedule."""

    _attr_translation_key = "wash_scheduled_finish"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        registry = er.async_get(self.hass)
        target_unique_ids = {
            UNIQUE_ID_WASH_DELAY_NUMBER.format(self.config_id),
            UNIQUE_ID_WASH_PROGRAM_SELECT.format(self.config_id),
            UNIQUE_ID_WASH_PROGRAM_TYPE_SELECT.format(self.config_id),
            UNIQUE_ID_WASH_DRY_SELECT.format(self.config_id),
            UNIQUE_ID_WASH_SOIL_SELECT.format(self.config_id),
            UNIQUE_ID_WASH_STEAM_SWITCH.format(self.config_id),
            UNIQUE_ID_WASH_TEMP_SELECT.format(self.config_id),
            UNIQUE_ID_WASH_ESTIMATED_DURATION.format(self.config_id),
        }
        for _, _, uid_suffix, _ in WASH_OPTIONS:
            target_unique_ids.add(f"{self.config_id}-{uid_suffix}")

        @callback
        def _on_state_changed(event: Any) -> None:
            entity_id: str = event.data.get("entity_id", "")
            if not entity_id.startswith(("select.", "switch.", "number.", "sensor.")):
                return
            entry = registry.async_get(entity_id)
            if entry is not None and entry.config_entry_id == self.config_id:
                if entry.unique_id in target_unique_ids:
                    self.async_write_ha_state()

        self.async_on_remove(
            self.hass.bus.async_listen(EVENT_STATE_CHANGED, _on_state_changed)
        )

    def _estimated_duration_minutes(self) -> int | None:
        """Return the current value of the estimated duration sensor, or None."""
        registry = er.async_get(self.hass)
        eid = registry.async_get_entity_id(
            "sensor", DOMAIN, UNIQUE_ID_WASH_ESTIMATED_DURATION.format(self.config_id)
        )
        state = self.hass.states.get(eid) if eid else None
        if state is None:
            return None
        # Core publishes the user-selected duration unit. Unitless legacy
        # states use native minutes. Accept only whole cycle minutes after
        # conversion, allowing for floating-point round trips (e.g. 199 min).
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT, UnitOfTime.MINUTES)
        if not isinstance(unit, str) or unit not in DurationConverter.VALID_UNITS:
            return None
        with contextlib.suppress(ValueError, OverflowError):
            minutes = DurationConverter.convert(
                float(state.state), unit, UnitOfTime.MINUTES
            )
            whole = round(minutes)
            if whole > 0 and isclose(minutes, whole, rel_tol=0, abs_tol=1e-7):
                return whole
        return None

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None

    @property
    def native_value(self) -> dt.datetime | None:
        status = cast(WashingMachineStatus | None, self.coordinator.data)
        if status is None:
            return None
        if status.machine_state in (MachineState.RUNNING, MachineState.PAUSED):
            remaining = status.remaining_minutes or 0
            # A cached RemTime is relative to the read that supplied it.
            observed = cast(CBDOCoordinator, self.coordinator).last_successful_read
            if observed is None or remaining <= 0:
                return None
            return _safe_finish(observed, remaining)
        if status.machine_state == MachineState.DELAYED_START_PROGRAMMED:
            coordinator = cast(CBDOCoordinator, self.coordinator)
            start = coordinator.wash_scheduled_start
            duration = status.remaining_minutes
            if start is not None and duration > 0:
                return _safe_finish(start, duration)
            return None
        if status.machine_state in (
            MachineState.IDLE,
            MachineState.DELAYED_START_SELECTION,
        ):
            estimated = self._estimated_duration_minutes()
            if estimated is None:
                return None
            delay = _read_delay_minutes(self.hass, self.config_id)
            if delay is None:
                return None
            return _safe_finish(dt_util.now(), delay + estimated)
        return None

    @property
    def device_class(self) -> SensorDeviceClass:
        return SensorDeviceClass.TIMESTAMP

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_SCHEDULED_FINISH.format(self.config_id)

    @property
    def icon(self) -> str:
        return "mdi:clock-end"


def _resolve_program_from_select(
    hass,
    config_entry: ConfigEntry,
    programs: list[WashingMachineWashProgram],
) -> WashingMachineWashProgram | None:
    """Return the currently selected program, preferring the program-select entity state."""
    registry = er.async_get(hass)
    config_id = config_entry.entry_id
    lang = config_entry.data.get(CONF_KEY_PROGRAM_LANGUAGE, hass.config.language)

    prog_eid = registry.async_get_entity_id(
        "select", DOMAIN, UNIQUE_ID_WASH_PROGRAM_SELECT.format(config_id)
    )
    prog_state = hass.states.get(prog_eid) if prog_eid else None
    if prog_state is not None and prog_state.state not in ("unavailable", "unknown"):
        if prog_state.attributes.get("ambiguous_program"):
            return None
        return next(
            (p for p in programs if p.localized_name(lang) == prog_state.state),
            None,
        )
    status = cast(
        WashingMachineStatus, hass.data[DOMAIN][config_id][DATA_KEY_COORDINATOR].data
    )
    matches = reported_programs(status, programs)
    return matches[0] if len(matches) == 1 else None


class _CandyWashProgramAttributeSensor(CandyBaseSensor):
    """Base for sensors that track a per-program attribute from the Simply-Fi catalog."""

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        config_entry: ConfigEntry,
        programs: list[WashingMachineWashProgram],
    ) -> None:
        super().__init__(coordinator, config_entry)
        self._programs = programs

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._track_dependency(
            "select", UNIQUE_ID_WASH_PROGRAM_SELECT.format(self.config_id)
        )

    def _current_program(self) -> WashingMachineWashProgram | None:
        return _resolve_program_from_select(
            self.hass, self.config_entry, self._programs
        )


def _dose_label(dose: int | None) -> str | None:
    """Only show the four documented detergent levels."""
    return f"{dose}/4" if dose is not None and 1 <= dose <= 4 else None


class CandyWashLiquidDetergentSensor(_CandyWashProgramAttributeSensor):
    """Suggested liquid detergent dose for the selected program (1–4 scale)."""

    _attr_translation_key = "wash_liquid_detergent"
    _attr_icon = "mdi:bottle-tonic"

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_LIQUID_DETERGENT.format(self.config_id)

    @property
    def native_value(self) -> StateType:
        program = self._current_program()
        return (
            _dose_label(program.liquid_detergent_dose) if program is not None else None
        )


class CandyWashPowderDetergentSensor(_CandyWashProgramAttributeSensor):
    """Suggested powder detergent dose for the selected program (1–4 scale)."""

    _attr_translation_key = "wash_powder_detergent"
    _attr_icon = "mdi:shaker-outline"

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_POWDER_DETERGENT.format(self.config_id)

    @property
    def native_value(self) -> StateType:
        program = self._current_program()
        return (
            _dose_label(program.powder_detergent_dose) if program is not None else None
        )


class CandyWashCycleCapacitySensor(_CandyWashProgramAttributeSensor):
    """Maximum recommended load in kg for the selected program."""

    _attr_translation_key = "wash_cycle_capacity"
    _attr_icon = "mdi:weight-kilogram"

    @property
    def unique_id(self) -> str:
        return UNIQUE_ID_WASH_CYCLE_CAPACITY.format(self.config_id)

    @property
    def native_value(self) -> StateType:
        program = self._current_program()
        if program is None or program.max_cycle_capacity is None:
            return None
        return program.max_cycle_capacity

    @property
    def native_unit_of_measurement(self) -> str:
        return "kg"
