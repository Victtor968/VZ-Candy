"""Enforce the Core floor for manual installs as well as HACS."""

from homeassistant import const as ha
from packaging.version import InvalidVersion, Version

MINIMUM_HA = "2026.12.3"


def supported_core() -> bool:
    """Check the running Core before opening a form or contacting the washer."""
    try:
        return Version(ha.__version__) >= Version(MINIMUM_HA)
    except InvalidVersion:
        return False
