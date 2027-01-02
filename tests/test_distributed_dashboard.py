"""Exercise the dashboard package with actual Home Assistant templates and registry IDs."""

from copy import deepcopy
from datetime import timedelta
import json
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

from homeassistant.helpers.template import Template
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest

from custom_components.vz_candy.dashboard import render


@pytest.fixture
def registry() -> dict:
    """Use unrelated translated names and a synthetic entry identity."""
    view = json.loads(render._TEMPLATE.read_text())
    rows = []
    for placeholder in sorted(
        render._references(view) - set(render._EXTERNAL.values())
    ):
        domain, name = placeholder.split(".")
        rows.append(
            {
                "platform": "vz_candy",
                "entity_id": f"{domain}.test_{name.removeprefix('vz_candy_')}",
                "unique_id": "test-entry-" + name.removeprefix("vz_candy_"),
                "config_entry_id": "test-entry",
            }
        )
    rows.append({"platform": "other", "entity_id": "sensor.test_meter"})
    rows.append({"platform": "automation", "entity_id": "automation.test_recovery"})
    return {"data": {"entities": rows}}


def test_dashboard_is_portable(registry):
    result = render.build_dashboard(registry)
    (view,) = result["views"]
    raw = json.dumps(view, ensure_ascii=False)
    assert view["path"] == "vz-candy"
    assert view["sections"][0]["cards"][1]["type"] == "custom:vz-candy-visual"
    assert "sensor.test_washer_dryer" in raw
    assert "button.test_wash_start_button" in raw
    assert "Consumi reali" not in raw
    assert "Recupero auto" not in raw
    assert not render._references(result)
    assert "Confermi" in raw
    assert not any(
        name in raw
        for name in ("bathroom_", "presa_lavatrice", "lavatrice_aggiornamento")
    )


def test_optional_devices_are_explicit(registry):
    result = render.build_dashboard(
        registry, {"power": "sensor.test_meter", "recovery": "automation.test_recovery"}
    )
    raw = json.dumps(result, ensure_ascii=False)
    assert "Consumi reali" in raw and "Potenza ultime 2 ore" in raw
    assert "automation.test_recovery" in raw
    assert "sensor.test_meter" in raw and "Questo mese" not in raw
    assert not render._references(result)


def test_optional_program_rows_removed(registry):
    registry["data"]["entities"] = [
        row
        for row in registry["data"]["entities"]
        if row.get("entity_id")
        not in {"switch.test_wash_nfc_switch", "select.test_wash_soil_select"}
    ]
    raw = json.dumps(render.build_dashboard(registry), ensure_ascii=False)
    assert "Livello di sporco" not in raw
    assert "Descrizione programma aggiuntivo" not in raw
    assert "Programmi aggiuntivi" not in raw
    assert "switch.test_wash_nfc_switch" not in raw


@pytest.mark.parametrize(
    "mutation", ["missing", "second", "duplicate", "unsafe", "no_entry"]
)
def test_invalid_registry_fails_closed(registry, mutation):
    rows = registry["data"]["entities"]
    if mutation == "missing":
        rows[:] = [
            row for row in rows if row["entity_id"] != "button.test_wash_start_button"
        ]
    elif mutation == "second":
        rows[0]["config_entry_id"] = "other"
    elif mutation == "duplicate":
        rows.append(deepcopy(rows[0]))
    elif mutation == "unsafe":
        rows[0]["entity_id"] = "button.invalid'"
    else:
        rows[0]["config_entry_id"] = None
    with pytest.raises(ValueError):
        render.build_dashboard(registry)


@pytest.mark.parametrize(
    "external",
    [
        {"unknown": "sensor.test_meter"},
        {"power": "automation.test_recovery"},
        {"power": "sensor.nonexistent"},
    ],
)
def test_optional_external_registry_validation(registry, external):
    with pytest.raises(ValueError, match="Invalid optional entity"):
        render.build_dashboard(registry, external)


def test_registry_with_unrelated_legacy_id(registry):
    registry["data"]["entities"].append(
        {
            "platform": "vz_candy",
            "entity_id": "sensor.retired",
            "unique_id": "legacy",
            "config_entry_id": "test-entry",
        }
    )
    assert "sensor.retired" not in json.dumps(render.build_dashboard(registry))


def test_cli_writes_json_only(registry, tmp_path, capsys):
    file = tmp_path / "entity_registry.json"
    file.write_text(json.dumps(registry))
    with patch.object(
        sys,
        "argv",
        ["render.py", "--registry", str(file), "--power", "sensor.test_meter"],
    ):
        render.main()
    assert json.loads(capsys.readouterr().out)["views"][0]["path"] == "vz-candy"
    with (
        patch.object(
            sys, "argv", ["render.py", "--registry", str(file.with_name("missing"))]
        ),
        pytest.raises(SystemExit) as exc,
    ):
        render.main()
    assert exc.value.code == 2


def test_cli_entrypoint(registry, tmp_path, capsys):
    file = tmp_path / "entity_registry.json"
    file.write_text(json.dumps(registry))
    with patch.object(sys, "argv", ["render.py", "--registry", str(file)]):
        runpy.run_path(render.__file__, run_name="__main__")
    assert json.loads(capsys.readouterr().out)["views"][0]["path"] == "vz-candy"


def test_future_template_with_unhandled_optional_reference_fails(registry, tmp_path):
    view = json.loads(render._TEMPLATE.read_text())
    view["sections"][0]["cards"].append(
        {"type": "markdown", "content": "{{ states('sensor.vz_candy_power') }}"}
    )
    template = tmp_path / "view.json"
    template.write_text(json.dumps(view))
    with (
        patch.object(render, "_TEMPLATE", template),
        pytest.raises(ValueError, match="Unresolved optional entity"),
    ):
        render.build_dashboard(registry)


async def test_resource_registration(hass):
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "vz_candy", {})
    resources = list(hass.http.app.router.resources())
    assert any(resource.canonical == "/vz_candy/dashboard" for resource in resources)
    files = Path(render.__file__).parent / "frontend"
    assert {path.name for path in files.iterdir()} == {
        "artwork.mjs",
        "telemetry.mjs",
        "vz-candy-visual-v1.js",
    }


async def test_bundled_markdown_with_real_ha_templates(hass, registry):
    view = render.build_dashboard(registry)["views"][0]
    machine = "sensor.test_washer_dryer"
    now = dt_util.utcnow()
    hass.states.async_set(
        machine,
        "Delayed start programmed",
        {
            "telemetry_confirmed": True,
            "last_successful_read": now.isoformat(),
            "remote_control": True,
            "program": 15,
            "temperature": 30,
            "spin_speed": 1200,
        },
    )
    hass.states.async_set(
        "sensor.test_wash_scheduled_start", (now + timedelta(hours=2)).isoformat()
    )
    hass.states.async_set("sensor.test_wash_estimated_duration", "129")
    hass.states.async_set("sensor.test_wash_program", "Special 49'")
    hass.states.async_set("sensor.test_wash_dry_target", "iron_dry")
    hass.states.async_set("sensor.test_wash_cycle_status", "Stopped")
    status = Template(view["sections"][0]["cards"][2]["content"], hass).async_render()
    program = Template(
        view["sections"][0]["cards"][3]["cards"][0]["content"], hass
    ).async_render()
    assert "Partenza confermata da Candy" in status and "2 h 9 min" in status
    assert "Special 49'" in program and "Pronto stiro" in program


@pytest.mark.parametrize(
    ("phase", "label"), [("spin", "Centrifuga"), ("drain", "Scarico")]
)
async def test_markdown_interpreted_phase_requires_fresh_read(
    hass, registry, phase, label
):
    view = render.build_dashboard(registry)["views"][0]
    content = view["sections"][0]["cards"][2]["content"]
    machine = "sensor.test_washer_dryer"
    attrs = {
        "telemetry_confirmed": True,
        "last_successful_read": dt_util.utcnow().isoformat(),
        "spin_speed": 800,
        "temperature": 30,
    }
    hass.states.async_set(machine, "Running", attrs)
    hass.states.async_set(
        "sensor.test_wash_cycle_status", "Wash", {"interpreted_phase": phase}
    )
    template = Template(content, hass)
    assert f"**Fase comunicata da Candy:** {label}" in template.async_render()
    hass.states.async_set(machine, "Running", {**attrs, "telemetry_confirmed": False})
    assert "**Fase comunicata da Candy:** Lavaggio" in template.async_render()
    hass.states.async_set(
        machine,
        "Running",
        {
            **attrs,
            "last_successful_read": (
                dt_util.utcnow() - timedelta(seconds=91)
            ).isoformat(),
        },
    )
    assert "**Fase comunicata da Candy:** Lavaggio" in template.async_render()
