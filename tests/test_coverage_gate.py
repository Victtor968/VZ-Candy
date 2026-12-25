"""Prevent the ordinary and combined coverage floors from drifting apart."""

from configparser import ConfigParser
from pathlib import Path
import shlex

import pytest

from scripts.check_coverage import check_coverage


def test_full_suite_measures_branches_and_checks_both_metrics():
    root = Path(__file__).resolve().parents[1]
    config = ConfigParser()
    config.read(root / "pytest.ini")
    options = shlex.split(config["pytest"]["addopts"])
    assert {
        "--cov-branch",
        "--cov=custom_components.vz_candy",
        "--cov-fail-under=99.50",
    } <= set(options)
    assert "--no-cov" not in options
    verify = (root / "scripts/verify.sh").read_text()
    assert verify.index("python -m pytest") < verify.index(
        "python -m scripts.check_coverage"
    )
    assert "--cov-report=" in verify


def report(lines=99500, branches=99500):
    return {
        "meta": {"branch_coverage": True},
        "totals": {
            "num_statements": 100000,
            "num_branches": 100000,
            "covered_lines": lines,
            "covered_branches": branches,
        },
    }


def test_exact_threshold_is_inclusive():
    check_coverage(report())
    check_coverage(report(lines=100000, branches=99000))


@pytest.mark.parametrize(
    ("lines", "branches", "message"),
    [
        (99499, 100000, "Statements"),
        (99500, 99499, "Combined"),
        (100000, 98999, "Combined"),
        (100001, 100000, "Invalid"),
        (100000, -1, "Invalid"),
    ],
)
def test_unrounded_counts_determine_result(lines, branches, message):
    with pytest.raises(SystemExit, match=message):
        check_coverage(report(lines, branches))


def test_absent_branch_measurements_fail_closed():
    missing = report()
    missing["meta"]["branch_coverage"] = False
    with pytest.raises(SystemExit, match="Branch coverage"):
        check_coverage(missing)
    empty = report(branches=0)
    empty["totals"]["num_branches"] = 0
    with pytest.raises(SystemExit, match="Invalid"):
        check_coverage(empty)
