"""Validate the local catalog and prevent concurrent control of the washer."""

from collections.abc import Mapping
from ipaddress import IPv4Address, IPv4Network
from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    CONF_IP_ADDRESS,
    CONF_PASSWORD,
    MAX_LENGTH_STATE_STATE,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant

from .client import (
    load_downloadable_programs,
    parse_json_object,
    parse_wash_programs,
    resolve_downloadable_programs,
)
from .client.model import WashingMachineWashProgram, is_downloadable_program_name
from .const import (
    CONF_KEY_BRAND,
    CONF_KEY_DEVICE_MODEL,
    CONF_KEY_DOWNLOADABLE_PROGRAMS,
    CONF_KEY_INTERFACE_TYPE,
    CONF_KEY_IS_WASHER_DRYER,
    CONF_KEY_MODE,
    CONF_KEY_PROGRAM_LANGUAGE,
    CONF_KEY_PROGRAMS,
    CONF_KEY_USE_ENCRYPTION,
    MODE_FULL_CONTROL,
    MODE_READ_ONLY,
)
from .model_profiles import CBDO485TWME_PROFILE as PROFILE, uses_cbdo_profile

_RANGES = tuple(
    IPv4Network(block) for block in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


class ControlConflict(ValueError):
    """Another integration may already control this washer."""


def _check_model(data: Mapping[str, Any]) -> None:
    if (
        not uses_cbdo_profile(data)
        or str(data.get(CONF_KEY_BRAND, "Candy")).strip().lower() != "candy"
        or data.get(CONF_KEY_IS_WASHER_DRYER, True) is not True
    ):
        raise ValueError("Incorrect model or interface")


def check_conflict(hass: HomeAssistant, address: str) -> None:
    """Check only the endpoint and activity of Candy entries."""
    for entry in hass.config_entries.async_entries("candy"):
        endpoint = entry.data.get(CONF_IP_ADDRESS)
        if (
            isinstance(endpoint, str)
            and endpoint.strip() == address
            and (entry.disabled_by is None or entry.state is ConfigEntryState.LOADED)
        ):
            raise ControlConflict("Another integration controls this endpoint")


def validate_local_address(hass: HomeAssistant, address: str) -> None:
    """Reject non-LAN endpoints and another active controller before any read."""
    ip = IPv4Address(address)
    if not any(
        ip in block and ip not in (block.network_address, block.broadcast_address)
        for block in _RANGES
    ):
        raise ValueError("A local unicast IPv4 address is required")
    check_conflict(hass, address)


def _catalog_rows(data: Mapping[str, Any], key: str) -> list[dict[str, Any]]:
    rows = data.get(key, [])
    if not isinstance(rows, list):
        raise TypeError("Invalid program catalog")
    return rows


def validate_entry(
    hass: HomeAssistant, data: Mapping[str, Any], *, importing: bool = False
) -> None:
    """Check user input again before constructing a client at startup."""
    _check_model(data)
    validate_local_address(hass, str(data.get(CONF_IP_ADDRESS, "")))
    mode = data.get(CONF_KEY_MODE, MODE_READ_ONLY)
    if mode not in (MODE_READ_ONLY, MODE_FULL_CONTROL):
        raise ValueError("Invalid mode")
    if data.get(CONF_KEY_USE_ENCRYPTION, True) is not False:
        key = data.get(CONF_PASSWORD)
        if (
            not isinstance(key, str)
            or len(key) != 16
            or not key.isascii()
            or not key.isprintable()
        ):
            raise ValueError("Invalid key")
    try:
        catalog = _catalog_rows(data, CONF_KEY_PROGRAMS)
        recipes = _catalog_rows(data, CONF_KEY_DOWNLOADABLE_PROGRAMS)
        programs = parse_wash_programs([_program(row) for row in catalog])
        language = data.get(CONF_KEY_PROGRAM_LANGUAGE, hass.config.language)
        for program in programs:
            # HA publishes the translated name after prefix removal and fallback
            # formatting. Validate that final value without truncating identities.
            label = program.localized_name(language)
            if (
                not program.name.isprintable()
                or len(label) > MAX_LENGTH_STATE_STATE
                or label.strip().casefold() in ("", STATE_UNKNOWN, STATE_UNAVAILABLE)
            ):
                raise ValueError("Invalid program label")
        if mode == MODE_FULL_CONTROL:
            if not programs:
                raise ValueError("No valid program")
            for program in programs:
                validate_program(program)
            for recipe in recipes:
                _validate_recipe(recipe)
        additions = load_downloadable_programs(recipes)
        if importing and mode == MODE_FULL_CONTROL:
            selectable = resolve_downloadable_programs(
                additions, programs, cbdo=True, reject_nonwashing=True
            )
            if len({recipe.position for recipe, _ in selectable}) != len(selectable):
                raise ValueError("Duplicate downloadable recipe ID")
    except (AttributeError, KeyError, TypeError, IndexError) as exc:
        raise ValueError("Malformed program catalog") from exc


def _decimal(value: object) -> int:
    """Reject booleans, fractions and malformed fields before legacy defaults apply."""
    if type(value) is int:
        return value
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        return int(value)
    raise ValueError("Invalid catalog integer")


_RECIPE_SETTINGS = ("temperature", "spin_speed", "soil_level")


def _validate_recipe(row: Mapping[str, Any]) -> None:
    # Excluded drying recipes use 255 for all three wash settings. Recheck
    # membership on every load so a future allowlist change fails closed.
    name = row.get("name")
    inactive = (
        isinstance(name, str)
        and bool(name.strip())
        and "position" in row
        and not is_downloadable_program_name(name)
        and all(str(row.get(field)) == "255" for field in _RECIPE_SETTINGS)
    )
    for key, limit in (
        ("position", 255),
        ("parent", 255),
        ("temperature", 90),
        ("spin_speed", 1400),
        ("soil_level", 3),
        ("options", 255),
        ("steam", 255),
    ):
        if key not in row or (key == "spin_speed" and str(row[key]).upper() == "MAX"):
            continue
        value = _decimal(row[key])
        if inactive and key in _RECIPE_SETTINGS:
            continue
        if not int(key == "position") <= value <= limit or (
            key == "spin_speed" and value % 100
        ):
            raise ValueError("Invalid recipe parameter")


def _valid_setting(default: int, maximum: int, bound: int, step: int) -> bool:
    return all(
        value == 255 or (0 <= value <= bound and value % step == 0)
        for value in (default, maximum)
    ) and (maximum == 255 or default == 255 or default <= maximum)


def _valid_soil_settings(program: WashingMachineWashProgram) -> bool:
    low, high, default = (
        program.min_soil_level,
        program.max_soil_level,
        program.default_soil_level,
    )
    # All three fields must agree before treating the control as absent.
    return (low, high, default) == (255, 255, 255) or (
        0 <= low <= high <= 3 and (default in (9, 255) or low <= default <= high)
    )


def validate_program(program: WashingMachineWashProgram) -> None:
    """Check normalized fields both at provisioning and before constructing a write."""
    if not (
        1 <= program.selector_position <= 255
        and program.program_type in ("W", "D", "WD")
        and 0 <= program.available_options <= 255
        and 0 <= program.pr_code <= 255
        and 0 <= program.dry <= 255
        and (
            program.selector_position_dry is None
            or 1 <= program.selector_position_dry <= 255
        )
        and _valid_setting(program.default_temperature, program.max_temperature, 90, 1)
        and _valid_setting(
            program.default_spin_speed, program.max_spin_speed, 1400, 100
        )
        and _valid_soil_settings(program)
    ):
        raise ValueError("Invalid program parameters")


def prepare_entry(hass: HomeAssistant, form: Mapping[str, Any]) -> dict[str, Any]:
    """Build an independent entry from the form and optional local JSON."""
    if form.get("model") is not True:
        raise ValueError("Model not confirmed")
    address = form[CONF_IP_ADDRESS].strip()
    control = form.get("control") is True
    data = {
        CONF_IP_ADDRESS: address,
        CONF_PASSWORD: form.get(CONF_PASSWORD, ""),
        CONF_KEY_USE_ENCRYPTION: True,
        CONF_KEY_DEVICE_MODEL: PROFILE.model,
        CONF_KEY_INTERFACE_TYPE: PROFILE.interface_type,
        CONF_KEY_IS_WASHER_DRYER: True,
        CONF_KEY_BRAND: "Candy",
        CONF_KEY_MODE: MODE_FULL_CONTROL if control else MODE_READ_ONLY,
        CONF_KEY_PROGRAM_LANGUAGE: hass.config.language,
    }
    raw = form.get("catalog", "").strip()
    if raw:
        origin = _read_catalog(raw)
        _check_model(origin)
        try:
            data[CONF_KEY_PROGRAMS] = [
                _program(row) for row in _catalog_rows(origin, CONF_KEY_PROGRAMS)
            ]
            recipes = _catalog_rows(origin, CONF_KEY_DOWNLOADABLE_PROGRAMS)
            if control:
                for recipe in recipes:
                    _validate_recipe(recipe)
            data[CONF_KEY_DOWNLOADABLE_PROGRAMS] = [
                {
                    k: v
                    for k, v in row.items()
                    if k
                    in {
                        "name",
                        "position",
                        "temperature",
                        "parent",
                        "spin_speed",
                        "soil_level",
                        "options",
                        "steam",
                    }
                    and type(v) in (str, int)
                }
                for row in recipes
            ]
        except (KeyError, AttributeError, TypeError) as exc:
            raise ValueError("Invalid program metadata") from exc
    validate_entry(hass, data, importing=True)
    return data


def _read_catalog(raw: str) -> Mapping[str, Any]:
    if len(raw) > 1_000_000:
        raise ValueError("Catalog too large")
    return parse_json_object(raw)


def _program(row: dict[str, Any]) -> dict[str, Any]:
    """Accept the two catalog layouts. Retain only public program parameters."""
    obj = row.get("program", row)
    if obj.get("command_parameters") and obj.get("parameters"):
        raise ValueError("Duplicate program parameter layouts")
    args = obj.get("command_parameters") or obj.get("parameters") or {}
    if isinstance(args, list):
        params = [cp.get("command_parameter", cp) for cp in args]
        args = {cp["name"]: cp["validation"] for cp in params}
        if len(args) != len(params):
            raise ValueError("Duplicate program parameter")
    if not isinstance(args, dict):
        raise TypeError("Invalid program parameters")
    position = _decimal(obj["position"])
    args = args.copy()
    if args.get("selector_position_dry") == "":
        del args["selector_position_dry"]
    # Position zero is discarded by parse_wash_programs. Only a matching
    # zero selector may carry the empty type of the physical dial placeholder.
    if (
        position == 0
        and args.get("program_type") == ""
        and _decimal(args.get("selector_position")) == 0
    ):
        del args["program_type"]
    allowed = {
        "selector_position",
        "selector_position_dry",
        "pr_code",
        "program_type",
        "dry",
        "default_temperature",
        "maximum_temperature",
        "default_spin_speed",
        "maximum_spin_speed",
        "minimum_soil_level",
        "maximum_soil_level",
        "default_soil_level",
        "steam",
        "steam_type",
        "default_duration",
        "remaining_time_soil_max",
        "remaining_time_soil_medium",
        "remaining_time_soil_min",
        "liquid_detergent_dose",
        "powder_detergent_dose",
        "max_cycle_capacity",
        "available_options",
    }
    for key in (
        "selector_position",
        "selector_position_dry",
        "pr_code",
        "dry",
        "maximum_temperature",
        "default_temperature",
        "maximum_spin_speed",
        "default_spin_speed",
        "minimum_soil_level",
        "maximum_soil_level",
        "default_soil_level",
        "available_options",
        "steam",
    ):
        if key in args and not 0 <= _decimal(args[key]) <= (
            1400 if key.endswith("spin_speed") else 255
        ):
            raise ValueError("Invalid numeric program parameter")
    if "program_type" in args and str(args["program_type"]).upper() not in (
        "W",
        "D",
        "WD",
    ):
        raise ValueError("Invalid program type")
    if not isinstance(obj["name"], str) or not obj["name"]:
        raise ValueError("No program name")
    return {
        "name": obj["name"],
        "position": position,
        "command_parameters": {
            k: v for k, v in args.items() if k in allowed and type(v) in (str, int)
        },
    }
