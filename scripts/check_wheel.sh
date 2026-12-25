#!/bin/sh
# Verify packaging without network access or altering the source tree.
set -eu
scratch="$(mktemp -d)"
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
mkdir "$scratch/project" "$scratch/wheels"
cp pyproject.toml README.md LICENSE.md "$scratch/project/"
cp -R custom_components docker docs scripts tests "$scratch/project/"
python -m pip wheel --no-deps --no-build-isolation --no-index \
    --wheel-dir "$scratch/wheels" "$scratch/project"
python - "$scratch/wheels" <<'PY'
from pathlib import Path
import sys
import zipfile

paths = list(Path(sys.argv[1]).glob("*.whl"))
assert len(paths) == 1, "Expected exactly one wheel"
component = Path("custom_components/vz_candy")
expected = {
    p.as_posix() for p in component.rglob("*")
    if p.is_file() and "__pycache__" not in p.parts
}
with zipfile.ZipFile(paths[0]) as wheel:
    actual = {
        name for name in wheel.namelist()
        if name.startswith("custom_components/") and not name.endswith("/")
    }
assert actual == expected, (expected - actual, actual - expected)
print(f"Verified wheel contents: {len(actual)} component files")
PY
