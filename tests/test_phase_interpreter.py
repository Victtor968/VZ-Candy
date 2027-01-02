"""Public historical replay and explicitly synthetic phase-transition cases."""

from datetime import datetime
import gzip
import json
from pathlib import Path
import unittest

from custom_components.vz_candy.client.model import (
    WashingMachineStatus,
    WashingMachineWashProgram,
)
from custom_components.vz_candy.model_profiles import (
    CBDO485TWME_PROFILE,
    DEFAULT_WASHER_PROFILE,
)
from custom_components.vz_candy.phase_interpreter import CyclePhaseInterpreter

EVIDENCE = Path(__file__).resolve().parents[1] / "docs" / "evidence"


def sample(phase=2, machine=2, spin=8, program=4, code=136, recipe="0", error=255):
    """Adapt observed phase fields or construct explicitly synthetic inputs."""
    return WashingMachineStatus.from_json(
        {
            "MachMd": str(machine),
            "PrPh": str(phase),
            "Pr": str(program),
            **({"PrCode": str(code)} if code is not None else {}),
            "RecipeId": recipe,
            "Temp": "30",
            "SpinSp": str(spin),
            "RemTime": "10",
            "WiFiStatus": "1",
            **({"Err": str(error)} if error is not None else {}),
        },
        remaining_time_in_minutes=True,
    )


class TestCyclePhase(unittest.TestCase):
    def interpreter(self, programs=(), profile=CBDO485TWME_PROFILE):
        return CyclePhaseInterpreter(profile, list(programs))

    def test_synthetic_sequence(self):
        interpreter = self.interpreter()
        for phase, expected in [
            (2, None),
            (3, None),
            (4, None),
            (4, None),
            (2, "spin"),
            (2, "spin"),
            (3, None),
            (2, None),
            (4, None),
            (2, "spin"),
            (6, None),
            (2, None),
        ]:
            assert interpreter.observe(sample(phase)) == expected

    def test_synthetic_pause_and_boundaries(self):
        for boundary in [
            sample(0, 1),
            sample(5, 7),
            sample(7, 6),
            sample(error=3),
            sample(255),
            sample(8),
            sample(1),
            sample(2, 0),
            sample(2, 5),
            sample(program=5),
            sample(code=137),
            sample(recipe="D_33"),
        ]:
            with self.subTest(boundary=boundary):
                interpreter = self.interpreter()
                interpreter.observe(sample(4))
                assert interpreter.observe(sample(2, 3)) == "spin"
                assert interpreter.observe(boundary) is None
                assert interpreter.observe(sample()) is None
        interpreter = self.interpreter()
        interpreter.observe(sample(4))
        interpreter.reset()
        assert interpreter.observe(sample()) is None

    def test_synthetic_disabled_and_transient_zero(self):
        for initial, expected in [(0, "drain"), (8, "spin")]:
            interpreter = self.interpreter()
            interpreter.observe(sample(spin=initial))
            interpreter.observe(sample(4, spin=0))
            assert interpreter.observe(sample(spin=0)) == expected
            assert interpreter.observe(sample(spin=0)) == expected
            assert interpreter.observe(sample(6, spin=0)) is None
        interpreter = self.interpreter()
        interpreter.observe(sample(4, spin=0))
        assert interpreter.observe(sample(spin=0)) == "spin"

    def test_synthetic_transient_zero_during_rinse_retains_selected_spin(self):
        """A transient zero before Last rinse must not erase a known spin setting."""
        interpreter = self.interpreter()
        assert interpreter.observe(sample(2, spin=8)) is None
        assert interpreter.observe(sample(3, spin=0)) is None
        assert interpreter.observe(sample(4, spin=0)) is None
        assert interpreter.observe(sample(2, spin=0)) == "spin"
        assert interpreter.observe(sample(5, 7, spin=0)) is None
        assert interpreter.observe(sample(2, spin=0)) is None

    def test_synthetic_pause_and_resume_after_last_rinse(self):
        interpreter = self.interpreter()
        interpreter.observe(sample())
        assert interpreter.observe(sample(4)) is None
        assert interpreter.observe(sample(2, 3, spin=0)) == "spin"
        assert interpreter.observe(sample(2, 2, spin=0)) == "spin"

    def test_synthetic_standalone_spin_latch(self):
        drain = WashingMachineWashProgram.from_dict(
            {
                "position": 1,
                "name": "DUAL_WM_WD_PROGRAM_NAME_DRAIN_SPIN",
                "parameters": {"selector_position": 4, "pr_code": 136},
            }
        )
        for initial in (0, 8):
            with self.subTest(initial=initial):
                interpreter = self.interpreter([drain])
                expected = "drain" if initial == 0 else "spin"
                assert interpreter.observe(sample(spin=initial)) == expected
                assert interpreter.observe(sample(spin=0)) == expected
                assert interpreter.observe(sample(spin=8)) == "spin"
                assert interpreter.observe(sample(spin=0)) == "spin"
                assert interpreter.observe(sample(5, 7, spin=0)) is None
                assert interpreter.observe(sample(spin=0)) == "drain"

    def test_interpreted_phase_translation_slugs(self):
        component = EVIDENCE.parents[1] / "custom_components" / "vz_candy"
        for filename in (
            "strings.json",
            "translations/it.json",
            "translations/en.json",
        ):
            translations = json.loads((component / filename).read_text())
            states = translations["entity"]["sensor"]["wash_cycle_status"][
                "state_attributes"
            ]["interpreted_phase"]["state"]
            assert set(states) == {"spin", "drain"}

    def test_synthetic_standalone_identity(self):
        drain = WashingMachineWashProgram.from_dict(
            {
                "position": 1,
                "name": "DUAL_WM_WD_PROGRAM_NAME_DRAIN_SPIN",
                "parameters": {"selector_position": 4, "pr_code": 136},
            }
        )
        other = WashingMachineWashProgram.from_dict(
            {
                "position": 2,
                "name": "RAPID",
                "parameters": {"selector_position": 4, "pr_code": 136},
            }
        )
        for programs, status, expected in [
            ([drain], sample(), "spin"),
            ([drain], sample(code=137), None),
            ([drain], sample(recipe="D_1"), None),
            ([drain, other], sample(), None),
            ([], sample(), None),
        ]:
            assert self.interpreter(programs).observe(status) == expected
        interpreter = self.interpreter(profile=DEFAULT_WASHER_PROFILE)
        interpreter.observe(sample(4))
        assert interpreter.observe(sample()) is None

    def test_public_rapid14_64(self):
        rows = [
            json.loads(line)
            for line in (EVIDENCE / "2026-12-25-performance/hardware-samples.jsonl")
            .read_text()
            .splitlines()
        ]
        assert len(rows) == 64
        interpreter = self.interpreter()
        seen = set()
        results = []
        phases = {"Wash": 2, "Rinse": 3, "Last rinse": 4, "End": 5}
        for index, row in enumerate(rows):
            stamp = row["confirmed_read_seconds"]
            if not row["confirmed"] or stamp in seen:
                continue
            seen.add(stamp)
            result = interpreter.observe(
                sample(
                    phases[row["phase"]],
                    2 if row["state"] == "Running" else 7,
                    int(row["spin"]) // 100,
                    code=None,
                    recipe=None,
                    error=int(row["error_code"]),
                )
            )
            assert result == ("spin" if 35 <= index < 63 else None)
            results.append(result)
        assert len(seen) == 61
        assert results.count("spin") == 27

    def test_public_special49(self):
        interpreter = self.interpreter()
        seen = set()
        counts = {"spin": 0, "Drying": 0, "End": 0}
        phases = {
            "Stopped": 0,
            "Wash": 2,
            "Rinse": 3,
            "Last rinse": 4,
            "End": 5,
            "Drying": 6,
        }
        machines = {
            "Idle": 1,
            "Running": 2,
            "Delayed start programmed": 5,
            "Finished": 7,
        }
        previous = None
        after_rinse = False
        path = EVIDENCE / "2026-12-26-6a41855-special49/telemetry.jsonl.gz"
        with gzip.open(path, "rt") as source:
            for line in source:
                entities = json.loads(line)["entities"]
                machine = entities["sensor.washer"]
                attrs = machine["attributes"]
                stamp = attrs.get("last_successful_read")
                if not attrs.get("telemetry_confirmed") or stamp in seen:
                    continue
                seen.add(stamp)
                stamp = datetime.fromisoformat(stamp)
                if previous and (stamp - previous).total_seconds() >= 360:
                    interpreter.reset()
                    after_rinse = False
                previous = stamp
                phase = entities["sensor.washer_stato_ciclo_di_lavaggio"]["state"]
                if phase == "Last rinse":
                    after_rinse = True
                result = interpreter.observe(
                    sample(
                        phases[phase],
                        machines[machine["state"]],
                        attrs["spin_speed"] // 100,
                        program=attrs["program"],
                        code=attrs.get("program_code"),
                        recipe=None,
                        error=int(entities["sensor.washer_codice_di_errore"]["state"])
                        if entities["sensor.washer_codice_di_errore"]["state"].isdigit()
                        else None,
                    )
                )
                expected = "spin" if phase == "Wash" and after_rinse else None
                assert result == expected
                if result:
                    counts[result] += 1
                elif phase in ("Drying", "End"):
                    counts[phase] += 1
                    after_rinse = False
        assert counts == {"spin": 46, "Drying": 410, "End": 2}
