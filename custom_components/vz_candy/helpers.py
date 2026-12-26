from __future__ import annotations

from dataclasses import dataclass
import json
import logging
from pathlib import Path

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import DeviceInfo

from .client.model import (
    DownloadableProgram,
    WashingMachineStatistics,
    WashingMachineStatus,
    WashingMachineWashProgram,
)
from .const import (
    CONF_KEY_DEVICE_MODEL,
    DATA_KEY_COORDINATOR,
    DATA_KEY_WRITE_PENDING,
    DEVICE_NAME_WASHER_DRYER,
    DOMAIN,
    DUALTECH_DRY_TARGET_TO_VALUE,
    DUALTECH_VALUE_TO_DRY_TARGET,
    SUGGESTED_AREA_BATHROOM,
    UNIQUE_ID_WASH_DRY_TOTAL_CYCLES,
    UNIQUE_ID_WASH_TOTAL_CYCLES,
)
from .statistics import last_counter_state as _last_counter_state, parse_counter

_LOGGER = logging.getLogger(__name__)

_NOTIFICATION_STRINGS: dict[str, dict[str, str]] = json.loads(
    (Path(__file__).parent / "client" / "notification_strings.json").read_text(
        encoding="utf-8"
    )
)


def localized_notification_text(key: str, language: str) -> str:
    """Return the notification string for key, falling back to English."""
    translations = _NOTIFICATION_STRINGS[key]
    return translations.get(language, translations["en"])


@dataclass(frozen=True, slots=True)
class ProgramSelection:
    """A label may identify one standard program, one recipe, or neither."""

    standard: WashingMachineWashProgram | None = None
    recipe: tuple[DownloadableProgram, WashingMachineWashProgram] | None = None
    ambiguity: str | None = None


def has_drying_collision(
    selected: WashingMachineWashProgram | None,
    programs: list[WashingMachineWashProgram],
) -> bool:
    """Standalone drying identifies heat by dial position, never by target."""
    return (
        selected is not None
        and selected.is_dry
        and any(
            other is not selected
            and other.is_dry
            and other.selector_position == selected.selector_position
            for other in programs
        )
    )


def resolve_program_label(
    label: str | None,
    lang: str,
    programs: list[WashingMachineWashProgram],
    recipes: list[tuple[DownloadableProgram, WashingMachineWashProgram]],
) -> ProgramSelection:
    """Resolve the same identity for controls and Start, before applying filters."""
    standard = [p for p in programs if p.localized_name(lang) == label]
    additional = [r for r in recipes if r[0].category_prefixed(lang) == label]
    # A filter change must not reinterpret a selected recipe as a standard wash.
    if len(standard) > 1 or (standard and additional):
        return ProgramSelection(ambiguity="program")
    if additional:
        recipe, base = additional[0]
        # A legacy catalog can contain distinct labels for the same RecipeId
        # or more than one base with the API name used by the parent map.
        if (
            len(additional) > 1
            or sum(p.name == base.name for p in programs) != 1
            or sum(r.position == recipe.position for r, _ in recipes) != 1
        ):
            return ProgramSelection(ambiguity="recipe")
    return ProgramSelection(
        standard=standard[0] if standard else None,
        recipe=additional[0] if additional else None,
    )


def ensure_selection_editable(hass: HomeAssistant, config_id: str) -> None:
    """Freeze the acknowledged settings only while a control write owns a slot."""
    entry = hass.data[DOMAIN][config_id]
    statistics = getattr(entry[DATA_KEY_COORDINATOR], "statistics_pending", False)
    if entry.get(DATA_KEY_WRITE_PENDING, 0) > int(statistics):
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="command_in_progress"
        )


def remote_control_enabled(data: object) -> bool:
    """Return True when the appliance accepts remote commands."""
    return isinstance(data, WashingMachineStatus) and data.remote_control


def is_dualtech(interface_type: str | None) -> bool:
    """Return True if the interface_type belongs to the DualTech appliance family."""
    return (interface_type or "").strip().upper() == "3D_DUAL"


def dry_target_value_for_interface(target_name: str, interface_type: str | None) -> int:
    """Return numeric wire parameter value for drying target and interface type."""
    return DUALTECH_DRY_TARGET_TO_VALUE.get(target_name, 0)


def dry_target_label_for_interface(raw_code: int, interface_type: str | None) -> str:
    """Return drying target label string for raw telemetry code and interface type."""
    return DUALTECH_VALUE_TO_DRY_TARGET.get(raw_code, "no_dry")


def command_settling_delay(interface_type: str | None) -> int:
    """Return the post-command settling delay in seconds for the interface type."""
    return 15


def wash_device_name(config_entry: ConfigEntry) -> str:
    return DEVICE_NAME_WASHER_DRYER


def wash_device_info(config_entry: ConfigEntry) -> DeviceInfo:
    return _device_info(
        config_entry, wash_device_name(config_entry), SUGGESTED_AREA_BATHROOM
    )


def _device_info(
    config_entry: ConfigEntry, name: str, suggested_area: str
) -> DeviceInfo:
    """Build DeviceInfo without deprecated mapping access."""
    return DeviceInfo(
        identifiers={(DOMAIN, config_entry.entry_id)},
        name=name,
        translation_key="washer_dryer",
        manufacturer="Candy",
        model=config_entry.data[CONF_KEY_DEVICE_MODEL],
        suggested_area=suggested_area,
    )


device_info_for = _device_info


def get_appliance_error_notification_strings(
    appliance_type: str, error_code: int, language: str
) -> tuple[str, str] | None:
    """Return (title, message) for appliance error, or None if unknown code."""
    prefix = "wash"
    msg_key = f"{prefix}_error_{error_code}_message"
    if msg_key not in _NOTIFICATION_STRINGS:
        return None
    base_title = localized_notification_text(f"{prefix}_error_title", language)
    title = f"{base_title}: E{error_code:02d}"
    message = localized_notification_text(msg_key, language)
    return title, message


def restore_last_known_statistics(
    hass: HomeAssistant,
    config_entry_id: str,
    *,
    allow_native_only: bool = True,
) -> WashingMachineStatistics | None:
    """Recover counters from registered sensors before a new firmware read."""
    registry = er.async_get(hass)

    unique_id = UNIQUE_ID_WASH_TOTAL_CYCLES.format(config_entry_id)
    entity_id = registry.async_get_entity_id("sensor", DOMAIN, unique_id)
    dry_unique_id = UNIQUE_ID_WASH_DRY_TOTAL_CYCLES.format(config_entry_id)
    dry_entity_id = registry.async_get_entity_id("sensor", DOMAIN, dry_unique_id)

    # A displayed total skips the initial appliance read. Its missing sibling
    # can still be recovered from native metadata in the same snapshot.
    if not allow_native_only and not any(
        _last_counter_state(hass, uid, include_native=False) is not None
        for uid in (entity_id, dry_entity_id)
        if uid is not None
    ):
        return None

    wash_cycles: int | None = None
    if entity_id is not None:
        state = _last_counter_state(hass, entity_id)
        if state is not None:
            wash_cycles = int(state.state)
            _LOGGER.debug("Restored wash cycle counter from Home Assistant")

    dry_cycles: int | None = None
    cotton_cycles: int | None = None
    synthetic_cycles: int | None = None

    if dry_entity_id is not None:
        dry_state = _last_counter_state(hass, dry_entity_id)
        if dry_state is not None:
            dry_cycles = int(dry_state.state)
            cotton_cycles = parse_counter(dry_state.attributes.get("cotton_cycles"))
            synthetic_cycles = parse_counter(
                dry_state.attributes.get("synthetic_cycles")
            )
            if (
                (cotton_cycles or 0) > dry_cycles
                or (synthetic_cycles or 0) > dry_cycles
                or (
                    cotton_cycles is not None
                    and synthetic_cycles is not None
                    and cotton_cycles + synthetic_cycles != dry_cycles
                )
            ):
                cotton_cycles = synthetic_cycles = None
            _LOGGER.debug("Restored drying cycle counter from Home Assistant")

    if wash_cycles is None and dry_cycles is None:
        return None

    return WashingMachineStatistics(
        total_cycles=wash_cycles,
        total_drying_cycles=dry_cycles,
        drying_cotton_cycles=cotton_cycles,
        drying_synthetic_cycles=synthetic_cycles,
    )
