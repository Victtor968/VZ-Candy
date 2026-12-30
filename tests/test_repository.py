"""Protect project boundaries and public documentation from drift."""

import hashlib
import html
import json
from pathlib import Path
import re
import tomllib
from urllib.parse import unquote

import pytest
import yaml

from custom_components.vz_candy.compatibility import MINIMUM_HA
from custom_components.vz_candy.const import DOMAIN, PLATFORMS
from custom_components.vz_candy.provisioning import prepare_entry

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / DOMAIN


def read(name):
    return json.loads((COMPONENT / name).read_text())


def leaves(item):
    if not isinstance(item, dict):
        assert isinstance(item, str) and item.strip()
        return set(re.findall(r"\{[a-z_]+\}", item))
    return {key: leaves(value) for key, value in item.items()}


@pytest.mark.parametrize("language", ["it", "en"])
def test_translation_structure(language):
    assert leaves(read("strings.json")) == leaves(read(f"translations/{language}.json"))


def test_single_domain_and_license():
    manifest = read("manifest.json")
    assert manifest["domain"] == COMPONENT.name == "vz_candy"
    assert manifest["config_flow"] is manifest["single_config_entry"] is True
    assert manifest["dependencies"] == ["network"]
    assert manifest["after_dependencies"] == ["http"]
    assert (
        manifest["iot_class"] == "local_polling"
        and "CBDO485TWME/1-S" in manifest["name"]
    )
    assert not (COMPONENT.parent / "candy").exists()
    assert all((COMPONENT / (p + ".py")).is_file() for p in PLATFORMS)
    assert (COMPONENT / "LICENSE.md").read_bytes() == (ROOT / "LICENSE.md").read_bytes()
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert manifest["version"] == meta["version"]
    hacs = json.loads((ROOT / "hacs.json").read_text())
    assert hacs == {"name": manifest["name"], "homeassistant": MINIMUM_HA}
    assert meta["requires-python"] == ">=3.14.2"
    assert f"homeassistant>={MINIMUM_HA}" in meta["dependencies"]
    assert (
        f"homeassistant>={MINIMUM_HA}"
        in (ROOT / "requirements.txt").read_text().splitlines()
    )
    assert (
        f"pytest-homeassistant>={MINIMUM_HA}"
        in (ROOT / "requirements.test.txt").read_text().splitlines()
    )
    assert all(not req.startswith("homeassistant") for req in manifest["requirements"])
    assert set(manifest["requirements"]) <= set(meta["dependencies"])


def test_marketplace_packaging_and_validation():
    manifest = read("manifest.json")
    assert manifest["issue_tracker"] == "https://github.com/Victtor968/VZ-Candy/issues"
    for name, size in (("icon.png", 256), ("icon@2x.png", 512)):
        data = (COMPONENT / "brand" / name).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        assert data[12:16] == b"IHDR"
        assert int.from_bytes(data[16:20], "big") == size
        assert int.from_bytes(data[20:24], "big") == size
    workflow = yaml.safe_load((ROOT / ".github/workflows/test.yml").read_text())
    validator = workflow["jobs"]["marketplace"]["steps"][0]
    assert re.fullmatch(r"hacs/action@[0-9a-f]{40}", validator["uses"])
    assert validator["with"] == {"category": "integration", "comment": False}


def test_ci_matrix_uses_offline_services():
    config = yaml.safe_load((ROOT / "compose.yaml").read_text())
    workflow = yaml.safe_load((ROOT / ".github/workflows/test.yml").read_text())
    assert workflow["permissions"] == {"contents": "read"}
    services = config["services"]
    assert set(services) == {"test", "test-stable", "runtime", "hassfest", "dashboard"}
    assert all(x["network_mode"] == "none" for x in services.values())
    assert all(
        "@sha256:" in services[x]["image"] for x in ("runtime", "hassfest", "dashboard")
    )
    configs = workflow["jobs"]["test"]["strategy"]["matrix"]["include"]
    assert {(c["service"], c["ha"], c["python"]) for c in configs} == {
        ("test", "2026.12.3", "3.14"),
        ("test-stable", "stable", "3.14"),
    }
    assert MINIMUM_HA == "2026.12.3"
    assert services["test"]["image"].endswith(":ha-" + MINIMUM_HA)
    assert services["test"]["build"]["target"] == "minimum"
    assert ":" + MINIMUM_HA + "@sha256:" in services["runtime"]["image"]
    lock = (ROOT / "docker" / "requirements-3.14.lock").read_text()
    for package in ("homeassistant", "pytest-homeassistant"):
        assert f"{package}=={MINIMUM_HA} " in lock
    assert services["test-stable"]["build"]["target"] == "stable"
    assert services["test-stable"]["build"]["args"]["HA_VERSION"] == "${HA_STABLE:-}"
    triggers = yaml.load(
        (ROOT / ".github/workflows/test.yml").read_text(), Loader=yaml.BaseLoader
    )["on"]
    assert (
        triggers["schedule"]
        and "workflow_dispatch" in triggers
        and "pull_request" in triggers
        and triggers["push"]["branches"] == ["main"]
    )
    steps = workflow["jobs"]["test"]["steps"]
    command = next(step["run"] for step in steps if "run" in step)
    artifact = steps[-1]
    assert (
        artifact["uses"]
        == "actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9"
    )
    assert artifact["if"] == "always()"
    assert artifact["with"]["name"] == "test-report-${{ matrix.service }}"
    assert artifact["with"]["path"] == "test-report-${{ matrix.service }}.txt"
    assert "exit 1" in command
    assert 'HA_STABLE="$(python3 scripts/stable_version.py)"' in command
    assert 'sh scripts/verify.sh "$CHANNEL" "$PYTHON_SERIES"' in command
    assert workflow["jobs"]["test"]["strategy"]["fail-fast"] is False
    assert "--cov-fail-under=99.50" in (ROOT / "pytest.ini").read_text()


def _documentation_links(path):
    """Include images and cross-language links, skipping fenced examples."""
    text = re.sub(r"(?ms)^```.*?^```[^\n]*", "", path.read_text())
    for match in re.finditer(r"""\]\(([^)]+)\)|(?:href|src)=["']([^"']+)["']""", text):
        link = html.unescape(match[1] or match[2])
        if not link.startswith("https://"):
            yield unquote(link)


def test_manual_and_local_links():
    for path in (*ROOT.glob("README*.md"), *(ROOT / "docs").rglob("*.md")):
        for link in _documentation_links(path):
            relative, _, anchor = link.partition("#")
            target = (path.parent / relative).resolve() if relative else path
            assert target.is_relative_to(ROOT) and target.exists(), (path, link)
            if anchor:
                headings = re.findall(r"(?m)^#{1,6} +(.+)$", target.read_text())
                assert anchor in {
                    re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-")
                    for h in headings
                }, (path, link)


def test_sealed_evidence():
    root = ROOT / "docs/evidence"
    manifests = set(root.glob("*/SHA256SUMS"))
    assert {
        root / name / "SHA256SUMS"
        for name in ("2026-12-25-performance", "2026-12-25-ccccb55")
    } <= manifests
    for manifest in manifests:
        listed = set()
        for row in manifest.read_text().splitlines():
            digest, name = row.split(maxsplit=1)
            target = (manifest.parent / name).resolve()
            assert target.is_relative_to(manifest.parent) and target not in listed
            assert hashlib.sha256(target.read_bytes()).hexdigest() == digest, name
            listed.add(target)
        assert listed == {
            p
            for p in manifest.parent.rglob("*")
            if p.is_file() and p != manifest and not p.name.startswith(".")
        }


def test_translation_consistency_and_rating_plate_privacy():
    assert read("strings.json") == read("translations/en.json")
    image = ROOT / "docs/images/cbdo485twme-1-s-mod.png"
    data = image.read_bytes()
    # Pin the reviewed, redacted image so that an original or a file with
    # metadata cannot be substituted without a deliberate new privacy review.
    assert (
        hashlib.sha256(data).hexdigest()
        == "387daaaaf4a21dc297075854ca8e11d94543a0d9d8ab6382e00c50b50321a80d"
    )
    for manual in ["manuale.md", "manual.en.md"]:
        source = (image.parent.parent / manual).read_text()
        assert re.search(
            rf'<img src="images/{re.escape(image.name)}" [^>]+alt="[^"]+CBDO485TWME/1-S[^"]*"',
            source,
        )
    for path in (ROOT / "docs").glob("*.md"):
        for code in re.findall(r"```json\n(.*?)\n```", path.read_text(), re.DOTALL):
            json.loads(code)


def test_catalog_documentation_and_translated_form(hass):
    example = (
        (ROOT / "docs" / "catalogo.md")
        .read_text()
        .split("```json\n")[1]
        .split("```")[0]
    )
    form = {
        "model": True,
        "ip_address": "192.168.10.70",
        "password": "test-only-123456",
        "catalog": example,
    }
    assert prepare_entry(hass, form)["mode"] == "read_only"
    with pytest.raises(ValueError, match="No valid program"):
        prepare_entry(hass, dict(form, control=True))
    for filename in ("strings.json", "translations/en.json", "translations/it.json"):
        config = read(filename)["config"]
        for step in ("user", "reconfigure"):
            assert set(config["step"][step]["data"]) == {
                "ip_address",
                "password",
                "model",
                "control",
                "catalog",
                "automatic",
            }
        assert config["error"]["control_conflict"]
