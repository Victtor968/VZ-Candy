"""Resolve the current published Core release using only the standard library."""

import json
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen

ENDPOINT = "https://api.github.com/repos/home-assistant/core/releases/latest"
ROOT = Path(__file__).resolve().parents[1]


def release_number(tag: str) -> tuple[int, ...]:
    if not isinstance(tag, str) or not re.fullmatch(
        r"20[0-9]{2}\.(?:[1-9]|1[0-2])\.(?:0|[1-9][0-9]*)", tag
    ):
        raise ValueError("Invalid Core release number")
    return tuple(map(int, tag.split(".")))


def stable_version(release: dict, minimum: str) -> str:
    """Never silently substitute the minimum or a preview for a stable release."""
    if (
        not isinstance(release, dict)
        or release.get("draft") is not False
        or release.get("prerelease") is not False
    ):
        raise ValueError("Expected a published stable Core release")
    tag = release.get("tag_name")
    if release_number(tag) < release_number(minimum):
        raise ValueError("Release precedes the supported minimum")
    return tag


def resolve() -> str:
    minimum = json.loads((ROOT / "hacs.json").read_text())["homeassistant"]
    request = Request(
        ENDPOINT,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "vz-candy-ci"},
    )
    with urlopen(request, timeout=20) as response:
        payload = json.loads(response.read(2_000_000))
    return stable_version(payload, minimum)


if __name__ == "__main__":
    try:
        version = resolve()
    except (OSError, ValueError, KeyError, TypeError) as err:
        sys.exit(
            f"Cannot identify the current stable Home Assistant release ({type(err).__name__})"
        )
    sys.stdout.write(version + "\n")
