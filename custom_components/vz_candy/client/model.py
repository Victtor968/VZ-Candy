from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from functools import cache
import json
from pathlib import Path
from typing import Any

from ..model_profiles import HOURLY_DELAY_IDLE_SENTINEL

_PROGRAM_NAMES: dict[str, dict[str, str]] = json.loads(
    (Path(__file__).parent / "program_names.json").read_text(encoding="utf-8")
)

_NFC_PROGRAMS_RAW: list[dict[str, Any]] = json.loads(
    (Path(__file__).parent / "nfc_programs.json").read_text(encoding="utf-8")
)

# Maps DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_* → {translations, category_translations, description_translations}
# Used by load_downloadable_programs to filter and translate the cloud catalog.
_DOWNLOADABLE_PROGRAM_TRANSLATIONS: dict[str, dict[str, Any]] = {
    e["name"].replace("NFC_PROGRAM_NAME_", "DUAL_WM_WD_PROGRAM_DOWNLOAD_NAME_"): {
        "translations": e["translations"],
        "category_translations": e["category_translations"],
        "description_translations": e.get("description_translations", {}),
    }
    for e in _NFC_PROGRAMS_RAW
}


# Technical ceiling for a duration between two Python datetimes. The
# actual finish also depends on the start time, checked by the sensor.
_MAX_REMAINING_MINUTES = (datetime.max - datetime.min) // timedelta(minutes=1)


# Fixed table for canonical byte strings. Never retain arbitrary wire input.
_BYTE_VALUES = {str(n): n for n in range(256)}


def _wire_integer(value: Any) -> int:
    """Decode decimal firmware integers without truncating floats or accepting booleans."""
    if type(value) is str and (byte := _BYTE_VALUES.get(value)) is not None:
        return byte
    if type(value) is int:
        return value
    if isinstance(value, str) and value.isascii():
        if value.isdecimal() or (value[:1] in ("+", "-") and value[1:].isdecimal()):
            return int(value)
    raise ValueError("Malformed numeric washer register")


def valid_error_code(value: object) -> int | None:
    """Accept only native integer codes in the firmware register range."""
    return value if type(value) is int and 0 <= value <= 255 else None


def _wire_error(value: object) -> int:
    """Reject malformed reports instead of turning them into a zero alarm."""
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        value = int(value)
    code = valid_error_code(value)
    if code is None:
        raise ValueError("Invalid washer error register")
    return code


def _diagnostic(
    data: dict[str, Any], key: str, minimum: int = -(2**63), maximum: int = 2**63 - 1
) -> int | None:
    """Keep optional integers within signed 64-bit JSON storage limits."""
    if key not in data:
        return None
    value = _wire_integer(data[key])
    return value if minimum <= value <= maximum else None


class StatusCode(Enum):
    def __init__(self, code: int, label: str):
        self.code = code
        self.label = label

    def __str__(self):
        return self.label

    @classmethod
    @cache
    def from_code(cls, code: int):
        for state in cls:
            if code == state.code:
                return state
        raise ValueError(f"Unrecognized code when parsing {cls}: {code}")


class MachineState(StatusCode):
    # Synthetic state: not returned by the device API, but used internally when the
    # device is unreachable and the last known state was Finished or Idle.
    # This allows sensors to display "Off" instead of "unavailable".
    OFF = (0, "Off")
    IDLE = (1, "Idle")
    RUNNING = (2, "Running")
    PAUSED = (3, "Paused")
    DELAYED_START_SELECTION = (4, "Delayed start selection")
    DELAYED_START_PROGRAMMED = (5, "Delayed start programmed")
    ERROR = (6, "Error")
    FINISHED1 = (7, "Finished")
    FINISHED2 = (8, "Finished")

    DELAYED_START = DELAYED_START_PROGRAMMED
    FINISHED = FINISHED1


class CheckUpResult(StatusCode):
    NOT_RUN = (0, "Not run")
    OK = (1, "OK")
    PROBLEM = (2, "Problem detected")


class CheckUpState(StatusCode):
    IDLE = (0, "Idle")
    RUNNING = (1, "Running")
    COMPLETED = (2, "Completed")


class WashProgramState(StatusCode):
    UNKNOWN = (-1, "Unknown")  # Internal only. Never grant control for this state.
    STOPPED = (0, "Stopped")
    PRE_WASH = (1, "Pre-wash")
    WASH = (2, "Wash")
    RINSE = (3, "Rinse")
    LAST_RINSE = (4, "Last rinse")
    END = (5, "End")
    DRYING = (6, "Drying")
    ERROR = (7, "Error")
    STEAM = (8, "Steam")
    GOOD_NIGHT = (
        9,
        "Good Night rinse hold",
    )  # Rinse hold with water in drum; resume with Write=1&RestartGN=1
    SPIN = (10, "Spin")


# Confirmed via Simply-Fi APK CNYWasherDryerType (classes4.dex), AIDryerType.java, and live wire DryT:
# 0 = none, 1 = extra, 2 = pronto armadio (cupboard), 3 = pronto stiro (iron), 4 = cool-down, 9 = wool dry
class WasherDryerDryTarget(StatusCode):
    NO_DRY = (0, "no_dry")
    EXTRA_DRY = (1, "extra_dry")
    CUPBOARD_DRY = (2, "cupboard_dry")
    IRON_DRY = (3, "iron_dry")
    COOLDOWN = (4, "cooldown")
    TIME_120 = (5, "120_minutes")
    TIME_90 = (6, "90_minutes")
    TIME_60 = (7, "60_minutes")
    TIME_30 = (8, "30_minutes")
    WOOL_DRY = (9, "wool_dry")

    @classmethod
    def from_raw(cls, raw: Any) -> WasherDryerDryTarget | None:
        """Parse a wire DryT register value safely.

        Returns the matching WasherDryerDryTarget if raw is a valid digit
        string or integer in 0..9; returns None for empty, non-digit, or
        unrecognized codes (e.g. unequipped standalone washer sentinels).
        """
        if raw is None:
            return None
        val_str = str(raw).strip()
        if not (val_str.isascii() and val_str.isdecimal()):
            return None
        code = int(val_str)
        try:
            return cls.from_code(code)
        except ValueError:
            return None


@dataclass
class _WasherRegisters:
    """Common washer register fields inherited from upstream."""

    machine_state: MachineState
    program_state: WashProgramState
    program: int
    program_code: int | None
    temp: int
    spin_speed: int
    remaining_minutes: int
    remote_control: bool
    fill_percent: int | None  # 0...100
    # Extended fields
    error: int | None  # Err — 0 means no error
    delay_value: int | None  # DelVal — delay start value in minutes
    ntc_water: int | None  # NtcW — water NTC sensor (raw ADC)
    ntc_drum: int | None  # NtcD — drum NTC sensor (raw ADC)
    motor_speed_freq: int | None  # APSfreq — motor frequency
    motor_state: int | None  # motS — motor state
    unbalance_fault: int | None  # unbF — unbalance fault count
    unbalance_count: int | None  # unbC — unbalance count
    fault_count: int | None  # numF — total fault count
    dis_test_res: CheckUpResult | None  # DisTestRes — result of last diagnostic
    checkup_state: CheckUpState | None  # CheckUpState — diagnostic lifecycle
    soil_level: int | None  # SLevel — 0–4 soil level setting
    recipe_id: str | None  # RecipeId — downloadable program (e.g. "D_33")
    dry_target: WasherDryerDryTarget | None


@dataclass
class WashingMachineStatus(_WasherRegisters):
    """Decode washer registers and apply the selected model profile."""

    unrecognized_phase: int | None = None
    remote_disabled: bool = False

    @classmethod
    def from_json(
        cls,
        json,
        *,
        remaining_time_in_minutes: bool = False,
        delay_in_hours: bool = False,
        idle_delay_sentinel: int | None = HOURLY_DELAY_IDLE_SENTINEL,
    ):
        """Apply the selected model profile after decoding the common registers."""
        # Decode and validate the command-critical registers exactly once.
        phase_code = _wire_integer(json["PrPh"])
        machine_code = _wire_integer(json["MachMd"])
        program = _wire_integer(json["Pr"] if "Pr" in json else json["PrNm"])
        temp = _wire_integer(json["Temp"])
        spin = _wire_integer(json["SpinSp"])
        if not (
            0 <= machine_code <= 255
            and 0 <= program <= 255
            and 0 <= temp <= 255
            and 0 <= spin <= 255
        ):
            raise ValueError("Washer register outside its range")
        delay = _wire_integer(json["DelVal"]) if "DelVal" in json else None
        if not 0 <= phase_code <= 255:
            raise ValueError("Washer phase outside the register range")
        raw_remaining = _wire_integer(json["RemTime"])
        if raw_remaining < 0:
            raise ValueError("Negative washer remaining time")
        if raw_remaining > _MAX_REMAINING_MINUTES * (
            1 if remaining_time_in_minutes else 60
        ):
            raise ValueError("Unrepresentable washer remaining time")

        machine_state = MachineState.from_code(machine_code)
        try:
            program_state = WashProgramState.from_code(phase_code)
        except ValueError:
            if not (remaining_time_in_minutes or delay_in_hours):
                raise
            program_state = WashProgramState.UNKNOWN

        if delay_in_hours and delay is not None:
            if delay == idle_delay_sentinel and machine_state is MachineState.IDLE:
                delay = 0
            elif 0 <= delay <= 23:
                delay *= 60
            else:
                delay = None

        return cls(
            machine_state=machine_state,
            program_state=program_state,
            program=program,
            program_code=_diagnostic(json, "PrCode", minimum=0, maximum=255),
            temp=temp,
            spin_speed=spin * 100,
            remaining_minutes=raw_remaining
            if remaining_time_in_minutes
            else round(raw_remaining / 60),
            remote_disabled=json["WiFiStatus"] == "0",
            remote_control=json["WiFiStatus"] == "1"
            and program_state is not WashProgramState.UNKNOWN,
            fill_percent=_wire_integer(json["FillR"]) if "FillR" in json else None,
            error=_wire_error(json["Err"]) if "Err" in json else None,
            delay_value=delay,
            ntc_water=_diagnostic(json, "NtcW"),
            ntc_drum=_diagnostic(json, "NtcD"),
            motor_speed_freq=_diagnostic(json, "APSfreq"),
            motor_state=_diagnostic(json, "motS"),
            unbalance_fault=_diagnostic(json, "unbF"),
            unbalance_count=_diagnostic(json, "unbC"),
            fault_count=_diagnostic(json, "numF"),
            dis_test_res=CheckUpResult.from_code(int(json["DisTestRes"]))
            if "DisTestRes" in json
            else None,
            checkup_state=CheckUpState.from_code(int(json["CheckUpState"]))
            if "CheckUpState" in json
            else None,
            soil_level=_wire_integer(json["SLevel"]) if "SLevel" in json else None,
            recipe_id=str(json["RecipeId"]).strip()
            if json.get("RecipeId") is not None
            else None,
            dry_target=WasherDryerDryTarget.from_raw(json.get("DryT")),
            unrecognized_phase=phase_code
            if program_state is WashProgramState.UNKNOWN
            else None,
        )


def coherent_phase(status: WashingMachineStatus) -> bool:
    """Finished may retain the last phase, but idle cannot indicate active work."""
    return status.program_state not in {
        WashProgramState.UNKNOWN,
        WashProgramState.ERROR,
    } and (
        status.machine_state is not MachineState.IDLE
        or status.program_state in {WashProgramState.STOPPED, WashProgramState.END}
    )


def confirmed_error_code(status: object) -> int | None:
    """Ignore a zero code while a fault state or phase persists."""
    if not isinstance(status, WashingMachineStatus):
        return None
    code = valid_error_code(status.error)
    if code == 0 and (
        status.machine_state is MachineState.ERROR or not coherent_phase(status)
    ):
        return None
    return code


@dataclass
class WashingMachineWashProgram:
    position: int
    selector_position: int
    name: str
    pr_code: int
    max_temperature: int
    default_temperature: int
    max_spin_speed: int
    default_spin_speed: int
    min_soil_level: int
    max_soil_level: int
    default_soil_level: int
    steam: bool
    steam_type: str
    default_duration: int
    duration_soil_max: int
    duration_soil_medium: int
    duration_soil_min: int
    liquid_detergent_dose: int | None  # 1–4 dose level, or None if not applicable
    powder_detergent_dose: int | None  # 1–4 dose level, or None if not applicable
    max_cycle_capacity: int | None  # kg
    available_options: int  # OptMsk1 bitmask of valid options for this program
    program_type: str
    selector_position_dry: int | None
    dry_supported: bool
    dry: int

    @classmethod
    def from_dict(cls, program_dict: dict[str, Any]) -> WashingMachineWashProgram:
        """Parse a program entry from the Simply-Fi appliances JSON."""
        p = program_dict.get("program", program_dict)
        raw_params = p.get("command_parameters") or p.get("parameters") or []
        params: dict[str, str] = {}
        if isinstance(raw_params, dict):
            params = {k: str(v) for k, v in raw_params.items()}
        elif isinstance(raw_params, list):
            for cp in raw_params:
                if "command_parameter" in cp:
                    params[cp["command_parameter"]["name"]] = str(
                        cp["command_parameter"]["validation"]
                    )
                elif "name" in cp:
                    params[cp["name"]] = str(cp["validation"])

        def _int(key: str, fallback: int) -> int:
            val = params.get(key, "")
            try:
                return int(val)
            except ValueError, TypeError:
                return fallback

        def _int_or_none(key: str) -> int | None:
            val = params.get(key, "")
            try:
                result = int(val)
            except ValueError, TypeError:
                return None
            else:
                return result if result > 0 else None

        def _minutes(key: str) -> int:
            value = _int(key, 0)
            return value if 0 <= value <= _MAX_REMAINING_MINUTES else 0

        raw_name: str = p.get("name", "")
        for prefix in (
            "DUAL_WM_WD_PROGRAM_NAME_",
            "DUAL_WM_WD_",
            "NFC_PROGRAM_NAME_1D_",
            "NFC_PROGRAM_NAME_2D_",
            "NFC_PROGRAM_NAME_",
            "WA_PROG_",
            "NFC_CARE_",
        ):
            if raw_name.startswith(prefix):
                raw_name = raw_name[len(prefix) :]
                break
        if raw_name == "AUTO_CLEAN":
            raw_name = "AUTOCLEAN"

        raw_program_type: str = params.get("program_type", "").upper()
        if "WASH_AND_DRY" in raw_name.upper() or "WASH_DRY" in raw_name.upper():
            raw_program_type = "WD"
        elif not raw_program_type:
            if "_DRY" in raw_name.upper() or "DRY_" in raw_name.upper():
                raw_program_type = "D"
            else:
                raw_program_type = "W"

        capacity = _int_or_none("max_cycle_capacity")
        selector_position_dry = _int_or_none("selector_position_dry")
        dry_val = _int("dry", 0)
        dry_supported = (selector_position_dry is not None) or (dry_val > 0)

        return cls(
            position=int(p["position"]),
            selector_position=_int("selector_position", 0),
            name=raw_name,
            pr_code=_int("pr_code", 0),
            max_temperature=_int("maximum_temperature", 0),
            default_temperature=_int("default_temperature", 0),
            max_spin_speed=_int("maximum_spin_speed", 0),
            default_spin_speed=_int("default_spin_speed", 0),
            min_soil_level=_int("minimum_soil_level", 0),
            max_soil_level=_int("maximum_soil_level", 0),
            default_soil_level=_int("default_soil_level", 0),
            steam=_int("steam", 0) != 0,
            steam_type=params.get("steam_type", ""),
            default_duration=_minutes("default_duration"),
            duration_soil_max=_minutes("remaining_time_soil_max"),
            duration_soil_medium=_minutes("remaining_time_soil_medium"),
            duration_soil_min=_minutes("remaining_time_soil_min"),
            liquid_detergent_dose=_int_or_none("liquid_detergent_dose"),
            powder_detergent_dose=_int_or_none("powder_detergent_dose"),
            max_cycle_capacity=capacity
            if capacity is not None and capacity <= 8
            else None,
            available_options=_int("available_options", 0),
            program_type=raw_program_type,
            selector_position_dry=selector_position_dry,
            dry_supported=dry_supported,
            dry=dry_val,
        )

    @property
    def soil_adjustable(self) -> bool:
        """Only supported levels in a non-empty selection range are adjustable."""
        return 0 <= self.min_soil_level < self.max_soil_level <= 3

    @property
    def is_dry(self) -> bool:
        """Return True if this program is a standalone drying cycle.

        Note: Describes individual cycle type for program selectors and options,
        not physical appliance hardware identity.
        """
        if self.program_type:
            return self.program_type == "D"
        name_upper = self.name.upper()
        return (
            name_upper.endswith("_DRY")
            or "_DRY_" in name_upper
            or name_upper.startswith("DRY_")
        )

    @property
    def is_wash(self) -> bool:
        """Return True if this program includes a wash phase."""
        if self.program_type:
            return self.program_type in ("W", "WD")
        return not self.is_dry

    @property
    def is_wash_and_dry(self) -> bool:
        """Return True if this program supports combined wash and dry."""
        return (
            (self.program_type == "WD")
            or (self.is_wash and self.dry_supported)
            or ("WASH_AND_DRY" in self.name.upper())
            or ("WASH_DRY" in self.name.upper())
        )

    @property
    def display_name(self) -> str:
        return self.localized_name("en")

    def localized_name(self, language: str) -> str:
        """Return the program name in the given BCP-47 language code.

        Falls back to English, then to title-casing the raw key.
        """
        translations = _PROGRAM_NAMES.get(self.name, {})
        return (
            translations.get(language)
            or translations.get("en")
            or self.name.replace("_", " ").title()
        )

    def localized_description(self, language: str) -> str | None:
        """Return the program description in the given BCP-47 language code, or None."""
        translations = _PROGRAM_NAMES.get(self.name + "_DESCRIPTION", {})
        return translations.get(language) or translations.get("en") or None

    def command_soil(self, soil: int, *, at_90: bool) -> int:
        """Use Normal at 90 °C only for a Low override sent as SLevTgt."""
        if at_90 and soil == 1 and soil != self.default_soil_level:
            return 2
        return soil

    def duration_for_soil(self, soil: int) -> int:
        """Return duration in minutes for the given soil level."""
        if self.min_soil_level < self.max_soil_level:
            if soil <= 1:
                return self.duration_soil_min or self.default_duration
            if soil == 2:
                return self.duration_soil_medium or self.default_duration
            return self.duration_soil_max or self.default_duration
        return self.default_duration


@dataclass
class DownloadableProgram:
    """A special/downloadable program fetched from the Simply-Fi cloud catalog.

    Write-command parameters come from cloud wm_wd_programs; display translations
    come from nfc_programs.json (APK-sourced, explicit per-language strings).
    """

    position: int
    name: str
    parent: int  # Output index into parentToProgram.json; resolved to base program via priority walk
    temperature: int
    spin_speed: int | None  # RPM; None means "MAX" → use base.max_spin_speed
    soil_level: int
    options: int
    steam: int
    translations: dict[str, str]
    category_translations: dict[str, str]
    description_translations: dict[str, str]

    @property
    def recipe_id(self) -> str:
        return f"D_{self.position}"

    def display_name(self, lang: str) -> str:
        return self.translations.get(lang) or self.translations.get("en", self.name)

    def category_name(self, lang: str) -> str:
        return self.category_translations.get(lang) or self.category_translations.get(
            "en", ""
        )

    def category_prefixed(self, lang: str) -> str:
        return f"{self.category_name(lang)} - {self.display_name(lang)}"

    def description(self, lang: str) -> str:
        return self.description_translations.get(
            lang
        ) or self.description_translations.get("en", "")

    def resolve_soil_target(self, base: WashingMachineWashProgram) -> int:
        """Resolve effective soil level against a base program's constraints."""
        if base.min_soil_level <= self.soil_level <= base.max_soil_level and (
            self.soil_level > 0 or base.min_soil_level == 0
        ):
            return self.soil_level
        if base.min_soil_level <= base.default_soil_level <= base.max_soil_level:
            return base.default_soil_level
        return base.min_soil_level


def _safe_int(val: object, fallback: int) -> int:
    if isinstance(val, (int, str, float, bytes)):
        try:
            return int(val)
        except ValueError:
            return fallback
    return fallback


def is_downloadable_program_name(name: str) -> bool:
    """Whether this recipe can enter the user-selectable catalog."""
    return name in _DOWNLOADABLE_PROGRAM_TRANSLATIONS


def load_downloadable_programs(
    cloud_raw: list[dict[str, Any]],
) -> list[DownloadableProgram]:
    """Build DownloadableProgram list from cloud wm_wd_programs response.

    Only programs present in nfc_programs.json (APK allowlist) are included,
    since those are the only ones with user-visible translated display names.
    Dry-only programs are skipped via the nfc_programs.json allowlist (they have no translations).
    """
    result = []
    for entry in cloud_raw:
        position_str = entry.get("position", "")
        try:
            position = int(position_str)
        except ValueError, TypeError:
            continue
        name = entry.get("name", "")
        trans = _DOWNLOADABLE_PROGRAM_TRANSLATIONS.get(name)
        if trans is None:
            continue
        spin_raw = entry.get("spin_speed", "0")
        spin: int | None
        if str(spin_raw).upper() == "MAX":
            spin = None
        else:
            try:
                spin = int(spin_raw)
            except ValueError, TypeError:
                spin = None
        result.append(
            DownloadableProgram(
                position=position,
                name=name,
                parent=_safe_int(entry.get("parent"), 0),
                temperature=_safe_int(entry.get("temperature"), 0),
                spin_speed=spin,
                soil_level=_safe_int(entry.get("soil_level"), 0),
                options=_safe_int(entry.get("options"), 0),
                steam=_safe_int(entry.get("steam"), 0),
                translations=trans["translations"],
                category_translations=trans["category_translations"],
                description_translations=trans["description_translations"],
            )
        )
    return result


_WASH_COUNTER_KEYS = ("Temp0to30", "Temp40", "Temp60to90")
_COTTON_DRY_KEYS = (
    "DryCotton30",
    "DryCotton60",
    "DryCotton90",
    "DryCotton120",
    "DryCottonExtra",
    "DryCottonPA",
    "DryCottonPS",
)
_SYNTHETIC_DRY_KEYS = (
    "DrySynt30",
    "DrySynt60",
    "DrySynt90",
    "DrySynt120",
    "DrySyntExtra",
    "DrySyntPA",
    "DrySyntPS",
)


_COUNTER_GROUP = {
    **dict.fromkeys(_WASH_COUNTER_KEYS, 0),
    **dict.fromkeys(_COTTON_DRY_KEYS, 1),
    **dict.fromkeys(_SYNTHETIC_DRY_KEYS, 2),
}


@dataclass
class WashingMachineStatistics:
    total_cycles: int | None
    total_drying_cycles: int | None
    drying_cotton_cycles: int | None
    drying_synthetic_cycles: int | None

    def regresses(self, previous: WashingMachineStatistics) -> bool:
        """Protect each known counter, including totals recovered independently."""
        for current, old in (
            (self.total_cycles, previous.total_cycles),
            (self.total_drying_cycles, previous.total_drying_cycles),
            (self.drying_cotton_cycles, previous.drying_cotton_cycles),
            (self.drying_synthetic_cycles, previous.drying_synthetic_cycles),
        ):
            if old is not None and (current is None or current < old):
                return True
        return False

    @staticmethod
    def validate_counters(counters: dict[str, Any]) -> None:
        """Reject an invalid present counter rather than silently publishing a partial sum."""
        for key, value in counters.items():
            if key in _COUNTER_GROUP:
                text = str(value)
                if not (text.isascii() and text.isdecimal()):
                    raise ValueError("Malformed washer statistics counter")

    @classmethod
    def from_json(cls, json: dict[str, Any]) -> WashingMachineStatistics:
        # Program1..21 are 8-bit device counters that wrap at 256, which would
        # periodically collapse total_cycles by 256. Temp0to30/Temp40/Temp60to90
        # are wider counters tracking the same events (confirmed equal to the
        # program sum in captures), so they're used instead. Programs that never
        # heat may not increment any temperature bucket, causing a small
        # under-count — an accepted trade-off versus the wraparound.
        totals: list[int | None] = [None, None, None]
        for key, value in json.items():
            group = _COUNTER_GROUP.get(key)
            if group is None:
                continue
            # Preserve the permissive parser contract for malformed values.
            # The live client strictly validates every present register first.
            previous = totals[group] or 0
            totals[group] = previous + (int(value) if str(value).isdecimal() else 0)
        total, cotton_dry, synthetic_dry = totals
        return cls(
            total_cycles=total,
            total_drying_cycles=cotton_dry + synthetic_dry
            if cotton_dry is not None and synthetic_dry is not None
            else None,
            drying_cotton_cycles=cotton_dry,
            drying_synthetic_cycles=synthetic_dry,
        )
