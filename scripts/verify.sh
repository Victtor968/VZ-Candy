#!/bin/sh
# Run inside the selected disposable test container.
set -eu
export PYTHONDONTWRITEBYTECODE=1
python - "$1" "$2" <<'PY'
from importlib.metadata import version
import platform
import sys
ha, py = sys.argv[1:]
if ha != version("homeassistant") or ha != version("pytest-homeassistant") or py != ".".join(map(str, sys.version_info[:2])):
    raise SystemExit("Home Assistant or Python version mismatch")
print(f"Home Assistant {ha}, Python {platform.python_version()}, {platform.machine()}")
for package in ("pytest-homeassistant", "pytest", "pytest-cov", "coverage", "ruff", "ty"):
    print(f"{package} {version(package)}")
PY
python -m pip check
python -m pip list --format=json
ruff check .
# Apply a tighter ceiling to entry setup, polling and command preparation.
ruff check --select C901 --config 'lint.mccabe.max-complexity=15' \
    custom_components/vz_candy/__init__.py custom_components/vz_candy/button.py
ruff format --check .
ty check --python /usr/local --python-version "$2"
coverage_dir="$(mktemp -d)"
trap 'rm -rf "$coverage_dir"' EXIT
python -m pytest -q -p no:cacheprovider --show-capture=no --tb=short -ra \
    --cov-report="json:$coverage_dir/coverage.json"
python -m scripts.check_coverage < "$coverage_dir/coverage.json"
python -m scripts.benchmark_status
