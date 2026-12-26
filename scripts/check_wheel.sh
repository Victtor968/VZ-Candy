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
import base64
import csv
import hashlib
import io
from pathlib import Path
import sys
import zipfile

if not __debug__:
    raise SystemExit("Package checks require Python assertions")
paths = list(Path(sys.argv[1]).glob("*.whl"))
assert len(paths) == 1, "Expected exactly one wheel"
component = Path("custom_components/vz_candy")
expected = {
    p.as_posix() for p in component.rglob("*")
    if p.is_file() and "__pycache__" not in p.parts
}
with zipfile.ZipFile(paths[0]) as wheel:
    names = wheel.namelist()
    assert len(set(names)) == len(names), "Duplicate wheel member"
    assert wheel.testzip() is None, "Invalid wheel CRC"
    actual = {name for name in names if name.startswith("custom_components/")}
    assert actual == expected, (expected - actual, actual - expected)
    for name in actual:
        assert Path(name).read_bytes() == wheel.read(name), name
    index, = (name for name in names if name.endswith(".dist-info/RECORD"))
    rows = list(csv.reader(io.StringIO(wheel.read(index).decode("utf-8"))))
    assert len(rows) == len(names) and {row[0] for row in rows} == set(names)
    for name, digest, size in rows:
        if name == index:
            assert digest == size == ""
            continue
        data = wheel.read(name)
        encoded = base64.urlsafe_b64encode(hashlib.sha256(data).digest())
        assert digest == "sha256=" + encoded.decode("ascii").rstrip("="), name
        assert int(size) == len(data), name
print(f"Verified wheel contents: {len(actual)} component files and {len(rows)} RECORD entries")
PY
