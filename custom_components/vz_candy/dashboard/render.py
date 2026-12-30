"""Render the bundled Lavatrice view using a local HA entity registry export."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from typing import Any

_TEMPLATE = Path(__file__).with_name("view.it.json")
_REFERENCE = re.compile(
    r"\b(?:automation|binary_sensor|button|number|select|sensor|switch)\.vz_candy_[a-z0-9_]+\b"
)
_EXTERNAL = {
    "recovery": "automation.vz_candy_recovery",
    "power": "sensor.vz_candy_power",
    "power_state": "sensor.vz_candy_power_state",
    "energy_today": "sensor.vz_candy_energy_today",
    "energy_month": "sensor.vz_candy_energy_month",
}
_OPTIONAL = {
    *_EXTERNAL.values(),
    "sensor.vz_candy_wash_program_description",
    "select.vz_candy_wash_soil_select",
    "switch.vz_candy_wash_nfc_switch",
    "switch.vz_candy_wash_option_acquaplus",
    "switch.vz_candy_wash_option_hygiene",
    "switch.vz_candy_wash_option_prewash",
    "switch.vz_candy_wash_option_rinse_1",
}


def _references(node: Any) -> set[str]:
    return set(_REFERENCE.findall(json.dumps(node, ensure_ascii=False)))


def _entities(registry: dict[str, Any]) -> dict[str, str]:
    rows = registry["data"]["entities"]
    candy = [row for row in rows if row.get("platform") == "vz_candy"]
    entries = {row.get("config_entry_id") for row in candy}
    if len(entries) != 1 or None in entries or "" in entries:
        raise ValueError("Exactly one configured VZ Candy entry is required")
    (entry,) = entries
    mapped = {}
    for row in candy:
        entity = row["entity_id"]
        unique = row["unique_id"]
        if not unique.startswith(f"{entry}-"):
            continue
        suffix = unique.removeprefix(f"{entry}-")
        placeholder = f"{entity.split('.')[0]}.vz_candy_{suffix}"
        if (
            not re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", entity)
            or not _REFERENCE.fullmatch(placeholder)
            or placeholder in mapped
        ):
            raise ValueError("Ambiguous entity registry mapping")
        mapped[placeholder] = entity
    return mapped


def _render(node: Any, mapping: dict[str, str], missing: set[str]) -> Any:
    if isinstance(node, dict):
        card_type = node.get("type")
        if isinstance(node.get("entity"), str) and node["entity"] in missing:
            return None
        if (
            card_type in ("conditional", "tile", "history-graph")
            and _references(node) & missing
        ):
            return None
        if (
            card_type == "heading"
            and node.get("heading") == "Consumi reali"
            and set(_EXTERNAL.values()) - {_EXTERNAL["recovery"]} <= missing
        ):
            return None
        return {key: _render(value, mapping, missing) for key, value in node.items()}
    if isinstance(node, list):
        return [
            rendered
            for value in node
            if (rendered := _render(value, mapping, missing)) is not None
        ]
    if isinstance(node, str):
        return _REFERENCE.sub(
            lambda match: mapping.get(match.group(), match.group()), node
        )
    return node


def build_dashboard(
    registry: dict[str, Any], external: dict[str, str] | None = None
) -> dict[str, Any]:
    """Bind only verified registry entities, dropping unconfigured optional cards."""
    view = json.loads(_TEMPLATE.read_text(encoding="utf-8"))
    mapping = _entities(registry)
    entity_ids = {row["entity_id"] for row in registry["data"]["entities"]}
    for name, entity in (external or {}).items():
        placeholder = _EXTERNAL.get(name)
        if (
            placeholder is None
            or entity not in entity_ids
            or entity.split(".")[0] != placeholder.split(".")[0]
            or not re.fullmatch(r"(?:automation|sensor)\.[a-z0-9_]+", entity)
        ):
            raise ValueError(f"Invalid optional entity for {name}")
        mapping[placeholder] = entity
    missing = _references(view) - mapping.keys()
    if required := missing - _OPTIONAL:
        raise ValueError(
            "Full-control dashboard requires: " + ", ".join(sorted(required))
        )
    rendered = _render(view, mapping, missing)
    if _references(rendered) & missing:
        raise ValueError("Unresolved optional entity in dashboard")
    return {"views": [rendered]}


def main() -> None:
    """Write portable JSON (also valid YAML) without changing Home Assistant."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, required=True)
    for name in _EXTERNAL:
        parser.add_argument("--" + name.replace("_", "-"))
    args = parser.parse_args()
    external = {name: getattr(args, name) for name in _EXTERNAL if getattr(args, name)}
    try:
        registry = json.loads(args.registry.read_text(encoding="utf-8"))
        dashboard = build_dashboard(registry, external)
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.error(str(error))
    sys.stdout.write(json.dumps(dashboard, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
