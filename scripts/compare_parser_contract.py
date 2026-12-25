"""Generate deterministic, synthetic parser results for comparison across revisions."""

from dataclasses import asdict, is_dataclass
from enum import Enum
import json
from pathlib import Path
import sys

from custom_components.vz_candy.client.model import (
    WasherDryerDryTarget,
    WashingMachineStatistics,
    WashingMachineStatus,
    _wire_integer,
)

_PAYLOAD = json.loads(
    (
        Path(__file__).resolve().parents[1] / "tests/fixtures/washing_machine/idle.json"
    ).read_text()
)["statusLavatrice"]
_PAYLOAD.update(DelVal="2", MachMd="5", DryT="3", RemTime="129")
_COUNTERS = {"Temp0to30": "1200", "DryCotton60": "4", "DrySynt60": "8"}
_VALUES = [
    None,
    False,
    True,
    0,
    1,
    -1,
    1.0,
    1.5,
    23,
    24,
    255,
    256,
    "",
    "0",
    "1",
    "001",
    "+1",
    "-0",
    "-1",
    "+001",
    "255",
    "256",
    " 1",
    "1 ",
    "1\n",
    "1.5",
    "1_2",
    "+",
    "-",
    "１２",
    "١٢",
    "²",
    [],
    {},
]
_FIELDS = (
    "MachMd",
    "PrPh",
    "Pr",
    "PrNm",
    "Temp",
    "SpinSp",
    "RemTime",
    "DelVal",
    "DryT",
    "WiFiStatus",
)
_COUNTER_KEYS = (
    "Temp0to30",
    "Temp40",
    "Temp60to90",
    "DryCotton30",
    "DryCotton60",
    "DryCotton90",
    "DryCotton120",
    "DryCottonExtra",
    "DryCottonPA",
    "DryCottonPS",
    "DrySynt30",
    "DrySynt60",
    "DrySynt90",
    "DrySynt120",
    "DrySyntExtra",
    "DrySyntPA",
    "DrySyntPS",
    "UnknownCounter",
)


def _serialize(value):
    if isinstance(value, Enum):
        return {"code": value.code, "label": value.label}
    return str(value)


def _record(label, operation, *args, **kwargs):
    try:
        result = operation(*args, **kwargs)
        output = {"ok": asdict(result) if is_dataclass(result) else result}
    except (ValueError, KeyError, TypeError, OverflowError) as err:
        output = {"error": type(err).__name__, "message": str(err)}
    sys.stdout.write(
        json.dumps(
            [label, output], ensure_ascii=True, default=_serialize, sort_keys=True
        )
        + "\n"
    )


def main():
    """Compare equivalent synthetic success and rejection paths in two checkouts."""
    for n, value in enumerate([*_VALUES, "9" * 5000]):
        _record(f"wire/{n}", _wire_integer, value)
        _record(f"dry/{n}", WasherDryerDryTarget.from_raw, value)

    for minutes, delay_hours in (
        (False, False),
        (True, False),
        (False, True),
        (True, True),
    ):
        params = {"remaining_time_in_minutes": minutes, "delay_in_hours": delay_hours}
        prefix = f"{minutes}/{delay_hours}"
        for field in _FIELDS:
            candidates = _VALUES + (
                list(range(256))
                if field in ("MachMd", "PrPh", "DelVal", "DryT")
                else []
            )
            for n, value in enumerate(candidates):
                body = dict(_PAYLOAD)
                if field == "PrNm":
                    body.pop("Pr", None)
                body[field] = value
                before = dict(body)
                _record(
                    f"status/{prefix}/{field}/{n}",
                    WashingMachineStatus.from_json,
                    body,
                    **params,
                )
                assert body == before
            body = dict(_PAYLOAD)
            if field == "PrNm":
                body.pop("Pr", None)
            body.pop(field, None)
            _record(
                f"status/{prefix}/{field}/missing",
                WashingMachineStatus.from_json,
                body,
                **params,
            )

    for key in _COUNTER_KEYS:
        for n, value in enumerate(_VALUES):
            body = _COUNTERS | {key: value}
            _record(
                f"validate/{key}/{n}", WashingMachineStatistics.validate_counters, body
            )
            _record(f"statistics/{key}/{n}", WashingMachineStatistics.from_json, body)


if __name__ == "__main__":
    main()
