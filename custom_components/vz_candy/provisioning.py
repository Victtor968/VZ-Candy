"""Local setup. The legacy registry is consulted but never changed."""

from collections.abc import Mapping
from ipaddress import IPv4Address, IPv4Network
import json
from typing import Any

from homeassistant.const import CONF_IP_ADDRESS, CONF_PASSWORD
from homeassistant.core import HomeAssistant

from .client import load_downloadable_programs, parse_wash_programs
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


def _legacy(hass: HomeAssistant, address: str):
    return [
        entry
        for entry in hass.config_entries.async_entries("candy")
        if entry.data.get(CONF_IP_ADDRESS) == address
    ]


def _check_model(data: Mapping[str, Any]) -> None:
    if (
        not uses_cbdo_profile(data)
        or str(data.get(CONF_KEY_BRAND, "Candy")).strip().lower() != "candy"
        or data.get(CONF_KEY_IS_WASHER_DRYER, True) is not True
    ):
        raise ValueError("Incorrect model or interface")


def check_conflict(hass: HomeAssistant, address: str) -> None:
    if any(
        entry.disabled_by is None or entry.state.value == "loaded"
        for entry in _legacy(hass, address)
    ):
        raise ValueError("Another integration controls this endpoint")


def validate_entry(hass: HomeAssistant, data: Mapping[str, Any]) -> None:
    """Check user input again before constructing a client at startup."""
    _check_model(data)
    address = str(data.get(CONF_IP_ADDRESS, ""))
    ip = IPv4Address(address)
    if not any(
        ip in block and ip not in (block.network_address, block.broadcast_address)
        for block in _RANGES
    ):
        raise ValueError("A local unicast IPv4 address is required")
    check_conflict(hass, address)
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
        catalog = data.get(CONF_KEY_PROGRAMS, [])
        if not isinstance(catalog, list):
            raise TypeError("Invalid program catalog")
        programs = parse_wash_programs(catalog)
        if mode == MODE_FULL_CONTROL and (
            not programs
            or any(
                not 1 <= p.selector_position <= 255
                or p.program_type not in ("W", "D", "WD")
                or not 0 <= p.available_options <= 255
                or (
                    p.default_temperature != 255
                    and not 0 <= p.default_temperature <= 90
                )
                or (
                    p.default_spin_speed != 255
                    and not 0 <= p.default_spin_speed <= 1400
                )
                for p in programs
            )
        ):
            raise ValueError("No valid program")
        load_downloadable_programs(data.get(CONF_KEY_DOWNLOADABLE_PROGRAMS, []))
    except (AttributeError, KeyError, TypeError, IndexError) as exc:
        raise ValueError("Malformed program catalog") from exc


def prepare_entry(hass: HomeAssistant, form: Mapping[str, Any]) -> dict[str, Any]:
    """Never import an old password, serial, MAC, device ID or mutable entry."""
    if form.get("model") is not True:
        raise ValueError("Model not confirmed")
    address = form[CONF_IP_ADDRESS].strip()
    control = form.get("control") is True
    data = {
        CONF_IP_ADDRESS: address,
        CONF_PASSWORD: form[CONF_PASSWORD],
        CONF_KEY_USE_ENCRYPTION: True,
        CONF_KEY_DEVICE_MODEL: PROFILE.model,
        CONF_KEY_INTERFACE_TYPE: PROFILE.interface_type,
        CONF_KEY_IS_WASHER_DRYER: True,
        CONF_KEY_BRAND: "Candy",
        CONF_KEY_MODE: MODE_FULL_CONTROL if control else MODE_READ_ONLY,
        CONF_KEY_PROGRAM_LANGUAGE: hass.config.language,
    }
    raw = form.get("catalog", "").strip()
    if raw and form.get("reuse"):
        raise ValueError("Select one source")
    if raw or form.get("reuse"):
        origin = _source(hass, address, raw)
        _check_model(origin)
        try:
            data[CONF_KEY_PROGRAMS] = [
                _program(row) for row in origin.get(CONF_KEY_PROGRAMS, [])
            ]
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
                for row in origin.get(CONF_KEY_DOWNLOADABLE_PROGRAMS, [])
            ]
        except (KeyError, AttributeError, TypeError) as exc:
            raise ValueError("Invalid program metadata") from exc
    validate_entry(hass, data)
    return data


def _source(hass: HomeAssistant, address: str, raw: str) -> Mapping[str, Any]:
    if not raw:
        sources = _legacy(hass, address)
        if len(sources) != 1 or sources[0].disabled_by is None:
            raise ValueError("Select exactly one disabled source")
        return sources[0].data
    if len(raw) > 1_000_000:
        raise ValueError("Catalog too large")
    try:
        obj = json.loads(raw)
    except (RecursionError, OverflowError) as err:
        raise ValueError("Invalid catalog") from err
    if not isinstance(obj, dict):
        raise TypeError("Expected a catalog object")
    return obj


def _program(row: dict[str, Any]) -> dict[str, Any]:
    """Accept the two catalog layouts. Retain only public program parameters."""
    obj = row.get("program", row)
    args = obj.get("command_parameters") or obj.get("parameters") or {}
    if isinstance(args, list):
        params = [cp.get("command_parameter", cp) for cp in args]
        args = {cp["name"]: cp["validation"] for cp in params}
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
    if not isinstance(obj["name"], str) or not obj["name"]:
        raise ValueError("No program name")
    return {
        "name": obj["name"],
        "position": int(obj["position"]),
        "command_parameters": {
            k: v for k, v in args.items() if k in allowed and type(v) in (str, int)
        },
    }
