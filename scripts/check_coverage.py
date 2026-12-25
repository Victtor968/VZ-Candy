"""Keep the statement floor when pytest measures statements and branches together."""

import json
import sys


def check_coverage(report: dict) -> None:
    if report["meta"]["branch_coverage"] is not True:
        raise SystemExit("Branch coverage must be enabled")
    totals = report["totals"]
    lines, branches = totals["num_statements"], totals["num_branches"]
    hit_lines, hit_branches = totals["covered_lines"], totals["covered_branches"]
    if not (
        0 <= hit_lines <= lines
        and 0 <= hit_branches <= branches
        and min(lines, branches) > 0
    ):
        raise SystemExit("Invalid coverage counts")
    for label, covered, total in (
        ("Statements", hit_lines, lines),
        ("Combined", hit_lines + hit_branches, lines + branches),
    ):
        sys.stdout.write(
            f"{label} coverage {covered}/{total} ({covered / total:.4%})\n"
        )
        # Use the exact counts even when the displayed percentage rounds up.
        if covered * 10000 < total * 9950:
            raise SystemExit(f"{label} coverage below 99.50%")


if __name__ == "__main__":
    check_coverage(json.load(sys.stdin))
