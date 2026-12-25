"""Firmware settings for individually verified washer models."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta

from .const import (
    CONF_KEY_DEVICE_MODEL,
    CONF_KEY_INTERFACE_TYPE,
    CONF_KEY_IS_DISHWASHER,
    CONF_KEY_IS_TUMBLE_DRYER,
)


@dataclass(frozen=True, slots=True)
class WasherModelProfile:
    """Washer firmware behavior beyond the shared interface defaults."""

    model: str = ""
    interface_type: str = ""
    remaining_time_in_minutes: bool = False
    delay_in_hours: bool = False
    idle_delay_sentinel: int | None = None
    use_reported_delayed_duration: bool = False
    active_poll_interval: timedelta | None = None
    strict_legacy_statistics_prepare: bool = False
    flag_unverified_phase: bool = False
    unverified_error_codes: frozenset[int] = frozenset()
    preserve_error_on_missing_read: bool = False
    combined_dry_targets: frozenset[int] = frozenset()


# Preserve the idle value for callers that request the legacy hours conversion.
HOURLY_DELAY_IDLE_SENTINEL = 255

DEFAULT_WASHER_PROFILE = WasherModelProfile()

CBDO485TWME_PROFILE = WasherModelProfile(
    model="CBDO485TWME/1-S",
    interface_type="3D_DUAL",
    remaining_time_in_minutes=True,
    delay_in_hours=True,
    idle_delay_sentinel=HOURLY_DELAY_IDLE_SENTINEL,
    use_reported_delayed_duration=True,
    active_poll_interval=timedelta(seconds=20),
    strict_legacy_statistics_prepare=True,
    # The firmware phase disagreed with the observed phase on this appliance.
    flag_unverified_phase=True,
    # Keep the error code visible while its vendor meaning is unverified.
    unverified_error_codes=frozenset({255}),
    preserve_error_on_missing_read=True,
    # Automatic levels and fixed durations accepted in the combined-cycle Dry field.
    combined_dry_targets=frozenset({1, 2, 3, 5, 6, 7, 8}),
)


def washer_model_profile(
    data: Mapping[str, object], *, allow_local: bool = True
) -> WasherModelProfile:
    """Resolve the profile, requiring appliance metadata for command building."""
    if not allow_local and data.get("mode") != "full_control":
        return DEFAULT_WASHER_PROFILE
    if data.get(CONF_KEY_IS_DISHWASHER) or data.get(CONF_KEY_IS_TUMBLE_DRYER):
        return DEFAULT_WASHER_PROFILE
    model = str(data.get(CONF_KEY_DEVICE_MODEL) or "").strip().upper()
    interface = str(data.get(CONF_KEY_INTERFACE_TYPE) or "").strip().upper()
    profile = CBDO485TWME_PROFILE
    if model == profile.model and interface == profile.interface_type:
        return profile
    return DEFAULT_WASHER_PROFILE


def uses_cbdo_profile(data: Mapping[str, object]) -> bool:
    """Enable model behavior per entry, only with both identifiers."""
    return washer_model_profile(data) is CBDO485TWME_PROFILE
