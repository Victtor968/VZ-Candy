"""Report synthetic parser timing and transient allocations for audit comparison."""

import json
from pathlib import Path
from statistics import median
import sys
from timeit import repeat
import tracemalloc

from custom_components.vz_candy.client.model import (
    WashingMachineStatistics,
    WashingMachineStatus,
)

_PAYLOAD = json.loads(
    (
        Path(__file__).resolve().parents[1] / "tests/fixtures/washing_machine/idle.json"
    ).read_text()
)["statusLavatrice"]
_PAYLOAD.update(DelVal="2", MachMd="5", DryT="3", RemTime="129")
_COUNTERS = {"Temp0to30": "1200", "DryCotton60": "4", "DrySynt60": "8"}


def status_operation():
    status = WashingMachineStatus.from_json(
        _PAYLOAD, remaining_time_in_minutes=True, delay_in_hours=True
    )
    assert status.remaining_minutes == 129 and status.delay_value == 120


def statistics_operation():
    WashingMachineStatistics.validate_counters(_COUNTERS)
    counter = WashingMachineStatistics.from_json(_COUNTERS)
    assert counter.total_cycles == 1200 and counter.total_drying_cycles == 12


def combined():
    status_operation()
    statistics_operation()


def main():
    """Warm the parser, then report seven timing samples and one allocation run."""
    for name, operation in (
        ("status", status_operation),
        ("statistics", statistics_operation),
        ("combined", combined),
    ):
        for _ in range(1000):
            operation()
        samples = [
            elapsed * 1_000_000 / 100_000
            for elapsed in repeat(operation, number=100_000, repeat=7)
        ]
        tracemalloc.start()
        for _ in range(1000):
            operation()
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        sys.stdout.write(
            json.dumps(
                {
                    "operation": name,
                    "microseconds": samples,
                    "median_us": median(samples),
                    "traced_current": current,
                    "traced_peak": peak,
                }
            )
            + "\n"
        )


if __name__ == "__main__":
    main()
