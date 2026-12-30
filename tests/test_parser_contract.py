"""Contract checks for the optimized firmware decoding paths."""

import json
import os
from pathlib import Path
import re
import subprocess
import tomllib

import pytest
import yaml

from custom_components.vz_candy.client.model import (
    WasherDryerDryTarget,
    WashingMachineStatistics,
    WashingMachineStatus,
    WashProgramState,
    _wire_integer,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("raw", "expected"), [("001", 1), ("+1", 1), ("-0", 0), ("-12", -12), (255, 255)]
)
def test_wire_integer_accepts_existing_decimal_forms(raw, expected):
    assert _wire_integer(raw) == expected


@pytest.mark.parametrize(
    "raw", [True, False, 1.0, 1.5, "+", "-", " 1", "1\n", "١", "²", "1_0", None]
)
def test_wire_integer_still_rejects_malformed_forms(raw):
    with pytest.raises(ValueError, match="Malformed numeric washer register"):
        _wire_integer(raw)


def test_profiled_unknown_phase_keeps_input_and_disables_remote():
    status = json.loads(
        (ROOT / "tests/fixtures/washing_machine/idle.json").read_text()
    )["statusLavatrice"]
    status.update(PrPh="255", DelVal="+2", RemTime="129", DryT="03")
    before = dict(status)
    parsed = WashingMachineStatus.from_json(
        status, remaining_time_in_minutes=True, delay_in_hours=True
    )
    assert parsed.program_state is WashProgramState.UNKNOWN
    assert parsed.unrecognized_phase == 255
    assert not parsed.remote_control
    assert parsed.remaining_minutes == 129
    assert parsed.delay_value == 120
    assert parsed.dry_target is WasherDryerDryTarget.IRON_DRY
    assert status == before
    with pytest.raises(ValueError, match="Unrecognized code"):
        WashingMachineStatus.from_json(status)


@pytest.mark.parametrize("raw", [True, 1.5, "٠", "-1", "", None])
def test_counter_optimization_keeps_strict_validation(raw):
    with pytest.raises(ValueError, match="Malformed washer statistics counter"):
        WashingMachineStatistics.validate_counters(
            {"Temp0to30": 15, "DryCotton60": raw}
        )


def test_counter_groups_sum_independently_and_ignore_unknown_keys():
    counters = {
        "Temp0to30": "11",
        "Temp40": 15,
        "Temp60to90": "4",
        "DryCotton30": "2",
        "DryCotton120": 3,
        "DrySynt60": "6",
        "DrySyntPA": "1",
        "Unrecognized": False,
    }
    WashingMachineStatistics.validate_counters(counters)
    assert WashingMachineStatistics.from_json(counters) == WashingMachineStatistics(
        30, 12, 5, 7
    )


def test_english_catalog_and_manual_are_linked():
    italian = (ROOT / "docs/catalogo.md").read_text()
    english = (ROOT / "docs/catalog.en.md").read_text()
    assert json.loads(italian.split("```json\n")[1].split("```")[0]) == json.loads(
        english.split("```json\n")[1].split("```")[0]
    )
    readme = ROOT / "README.en.md"
    links = re.findall(r"\]\(([^)]+)\)", readme.read_text())
    assert "docs/manual.en.md" in links
    assert "docs/catalog.en.md" in links
    for link in links:
        if not link.startswith("https://"):
            assert (readme.parent / link.split("#")[0]).exists(), link


def test_integration_ci_reports_each_service():
    workflow = yaml.safe_load((ROOT / ".github/workflows/test.yml").read_text())
    integration = workflow["jobs"]["integration"]
    assert integration["strategy"]["fail-fast"] is False
    assert set(integration["strategy"]["matrix"]["service"]) == {
        "hassfest",
        "runtime",
        "dashboard",
    }
    artifact = integration["steps"][-1]
    assert artifact["if"] == "always()"
    assert artifact["with"]["name"] == "integration-report-${{ matrix.service }}"
    assert artifact["with"]["path"] == "integration-report-${{ matrix.service }}.txt"


@pytest.mark.parametrize(
    ("failure", "exit_code"),
    [("resolve", 1), ("build", 1), ("verify", 1), ("none", 0)],
)
def test_pipeline_preserves_report_and_failure(tmp_path, failure, exit_code):
    """Run the actual workflow shell with offline stubs at each failure boundary."""
    workflow = yaml.safe_load((ROOT / ".github/workflows/test.yml").read_text())
    command = next(
        step["run"] for step in workflow["jobs"]["test"]["steps"] if "run" in step
    )
    python_stub = tmp_path / "python3"
    python_stub.write_text(
        "#!/bin/sh\n"
        'if [ "$FAILURE" = resolve ]; then echo "resolution failed" >&2; exit 2; fi\n'
        'echo "2026.12.3"\n'
    )
    docker_stub = tmp_path / "docker"
    docker_stub.write_text(
        "#!/bin/sh\n"
        'case "$2" in\n'
        'build) echo "build attempted"; if [ "$FAILURE" = build ]; then exit 3; fi ;;\n'
        'run) echo "verification attempted"; if [ "$FAILURE" = verify ]; then exit 4; fi ;;\n'
        "*) exit 99 ;;\n"
        "esac\n"
        "exit 0\n"
    )
    for stub in (python_stub, docker_stub):
        stub.chmod(0o700)
    env = os.environ | {
        "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"],
        "CHANNEL": "stable",
        "SERVICE": "test-stable",
        "PYTHON_SERIES": "3.14",
        "FAILURE": failure,
    }
    result = subprocess.run(
        ["/bin/sh", "-eu", "-c", command],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    report = (tmp_path / "test-report-test-stable.txt").read_text()
    assert result.returncode == exit_code
    assert result.stdout == report
    if failure == "resolve":
        assert "resolution failed" in report
        assert "build attempted" not in report
    else:
        assert "Home Assistant 2026.12.3" in report
        assert "build attempted" in report
        assert ("verification attempted" in report) == (failure != "build")


def test_packaging_build_backend_matches_audited_lock():
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text())
    lock = (ROOT / "docker/build-backends.lock").read_text().splitlines()
    requirements = meta["build-system"]["requires"]
    assert {requirement.split("==")[0] for requirement in requirements} == {
        "setuptools",
        "wheel",
    }
    for requirement in requirements:
        assert any(line.startswith(requirement + " ") for line in lock)
    assert meta["tool"]["setuptools"]["packages"]["find"]["include"] == [
        "custom_components.vz_candy",
        "custom_components.vz_candy.*",
    ]
    workflow = yaml.safe_load((ROOT / ".github/workflows/test.yml").read_text())
    command = next(
        step["run"] for step in workflow["jobs"]["test"]["steps"] if "run" in step
    )
    assert "docker compose run --rm -T test sh scripts/check_wheel.sh" in command
