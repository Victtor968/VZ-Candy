"""Plan two display-only edits on a local dashboard copy. No Home Assistant I/O."""

from copy import deepcopy
import re
from typing import Any

_RAPID = """{% if cycle_state in ['Running','Paused'] and program_code == 4 and live_program == 'Rapid 14' %}
## Rapido · codice 4
_Candy indica Rapid 14 anche quando è stato selezionato Rapido 30._"""
_LIVE = re.compile(r"{% set live_program = states\('(sensor\.[a-z0-9_]+)'\) %}")


def rapid_block(program: str) -> str:
    """Distinguish a reported selector from a uniquely identified program."""
    if not re.fullmatch(r"sensor\.[a-z0-9_]+", program):
        raise ValueError("Invalid program sensor")
    return """{% if cycle_state in ['Running','Paused'] and program_code == 4 and (live_program == 'Rapid 14' or (live_program == '4' and is_state_attr('PROGRAM', 'ambiguous_program', true))) %}
## Rapido · codice 4
_La Candy non distingue con certezza la variante del programma Rapido._""".replace(
        "PROGRAM", program
    )


def plan_dashboard(
    view: dict[str, Any], old: str, new: str, program: str
) -> dict[str, Any]:
    """Fail closed on unexpected cards, targets, extra references or duplicates."""
    if (
        not re.fullmatch(r"select\.[a-z0-9_]+", old)
        or not re.fullmatch(r"sensor\.[a-z0-9_]+", new)
        or new == program
    ):
        raise ValueError("Invalid description mapping")
    replacement = rapid_block(program)
    result = deepcopy(view)
    edited = []

    def visit(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                visit(item)
        elif isinstance(node, dict):
            if node.get("entity") == old:
                if set(node) - {"entity", "name"}:
                    raise ValueError("Review description actions manually")
                node["entity"] = new
                edited.append("description")
            content = node.get("content")
            if (
                isinstance(content, str)
                and _LIVE.findall(content) == [program]
                and content.count(_RAPID) == 1
            ):
                node["content"] = content.replace(_RAPID, replacement)
                edited.append("rapid")
            for item in node.values():
                visit(item)
        elif isinstance(node, str) and old in node:
            raise ValueError("Unresolved legacy reference")

    visit(result)
    if sorted(edited) != ["description", "rapid"]:
        raise ValueError("Unexpected view structure")
    return result
