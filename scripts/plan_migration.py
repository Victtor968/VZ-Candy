"""Compare minimal entity inventories on stdin. Never open HA or its storage."""

import json
import re
import sys
from typing import Any

_MODEL = "CBDO485TWME/1-S"
_ID = re.compile(r"(binary_sensor|sensor|select|switch|number|button)\.[a-z0-9_]+")
_ROLE = re.compile(r"(washer_dryer|wash_[a-z0-9_]+)")


def _index(record: dict[str, Any], platform: str) -> dict[tuple[str, str], str]:
    if (
        set(record) != {"platform", "model", "entry", "entities"}
        or record["platform"] != platform
        or record["model"] != _MODEL
    ):
        raise ValueError("Unexpected inventory")
    entry = record["entry"]
    if not isinstance(entry, str) or not re.fullmatch(r"[a-zA-Z0-9_]+", entry):
        raise ValueError("Invalid entry")
    rows = record["entities"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("No entities")
    result = {}
    seen = set()
    for row in rows:
        if set(row) != {"entity_id", "unique_id"}:
            raise ValueError("Unexpected fields")
        entity, uid = row["entity_id"], row["unique_id"]
        match = _ID.fullmatch(entity)
        role = uid.removeprefix(entry + "-")
        if not match or uid == role or not _ROLE.fullmatch(role):
            raise ValueError("Unknown ID")
        key = (match[1], role)
        if key in result or entity in seen:
            raise ValueError("Ambiguous mapping")
        result[key] = entity
        seen.add(entity)
    return result


def compare(document: dict[str, Any]) -> dict[str, Any]:
    """Pair candidates by entity domain and stable role, never by display name."""
    if set(document) != {"old", "new"}:
        raise ValueError("Expected two inventories")
    old = _index(document["old"], "candy")
    new = _index(document["new"], "vz_candy")
    if document["old"]["entry"] == document["new"]["entry"] or set(old.values()) & set(
        new.values()
    ):
        raise ValueError("Overlapping inventories")
    return {
        "candidates": {old[key]: new[key] for key in sorted(old.keys() & new.keys())},
        "unmatched_old": sorted(old[k] for k in old.keys() - new.keys()),
        "unmatched_new": sorted(new[k] for k in new.keys() - old.keys()),
    }


def main() -> int:
    try:
        result = compare(json.load(sys.stdin))
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        sys.stderr.write("Inventari non validi o ambigui. Nessuna modifica eseguita.\n")
        return 2
    json.dump(result, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return int(bool(result["unmatched_old"] or result["unmatched_new"]))


if __name__ == "__main__":
    raise SystemExit(main())
