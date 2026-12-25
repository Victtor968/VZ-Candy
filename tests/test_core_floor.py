"""Older cores must never reach appliance I/O. Stable CI must never fall back."""

import ast
from io import BytesIO
import json
from pathlib import Path
from unittest.mock import patch

from homeassistant.exceptions import ConfigEntryError
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vz_candy import async_setup_entry
from custom_components.vz_candy.compatibility import MINIMUM_HA, supported_core
from custom_components.vz_candy.const import DOMAIN
from scripts import stable_version

RELEASE = {"tag_name": "2026.12.3", "draft": False, "prerelease": False}


@pytest.mark.parametrize(
    ("version", "allowed"),
    [
        ("2026.12.2", False),
        ("2026.12.3b1", False),
        ("2026.12.3rc1", False),
        ("2026.12.3", True),
        ("2026.12.10", True),
        ("2027.1.0", True),
        ("unreadable", False),
    ],
)
def test_version_boundary(version, allowed):
    with patch("homeassistant.const.__version__", version):
        assert supported_core() is allowed


async def test_old_core_cannot_contact_device(hass, aioclient_mock):
    entry = MockConfigEntry(domain=DOMAIN, data={})
    with (
        patch("homeassistant.const.__version__", "2026.12.2"),
        pytest.raises(ConfigEntryError, match=r"requires Home Assistant 2026\.12\.3"),
    ):
        await async_setup_entry(hass, entry)
    assert DOMAIN not in hass.data and not aioclient_mock.mock_calls


async def test_old_core_cannot_configure(hass, aioclient_mock):
    with patch("homeassistant.const.__version__", "2026.12.2"):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}
        )
    assert result["type"] == "abort"
    assert result["reason"] == "unsupported_core"
    assert result["description_placeholders"] == {"minimum": MINIMUM_HA}
    assert not hass.config_entries.async_entries(DOMAIN)
    assert not aioclient_mock.mock_calls
    restored = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert restored["type"] == "form" and restored["step_id"] == "user"
    hass.config_entries.flow.async_abort(restored["flow_id"])
    assert not aioclient_mock.mock_calls


@pytest.mark.parametrize(
    "release",
    [
        None,
        {},
        dict(RELEASE, prerelease=True),
        dict(RELEASE, draft=True),
        dict(RELEASE, draft="false"),
        dict(RELEASE, tag_name=None),
        *[
            dict(RELEASE, tag_name=t)
            for t in (
                "2026.12.2",
                "2027.1.0b1",
                "stable",
                "2027.0.0",
                "2027.13.1",
                "2027.1.1\nX=bad",
                "2027.1.1;exit",
            )
        ],
    ],
)
def test_ci_refuses_missing_unsafe_or_obsolete_versions(release):
    with pytest.raises(ValueError):
        stable_version.stable_version(release, MINIMUM_HA)


@pytest.mark.parametrize("tag", ["2026.12.3", "2026.12.10", "2027.1.0"])
def test_stable_resolver_takes_the_published_release(tag):
    response = BytesIO(json.dumps(dict(RELEASE, tag_name=tag)).encode())
    with patch.object(stable_version, "urlopen", return_value=response) as get:
        assert stable_version.resolve() == tag
        get.assert_called_once()
        assert (
            get.call_args.args[0].full_url
            == "https://api.github.com/repos/home-assistant/core/releases/latest"
        )
        assert get.call_args.kwargs["timeout"] == 20


def test_stable_resolver_never_substitutes_the_floor():
    with (
        patch.object(stable_version, "urlopen", side_effect=TimeoutError),
        pytest.raises(TimeoutError),
    ):
        stable_version.resolve()


def test_bootstrap_script_runs_before_the_container():
    """The host Python running the resolver can predate the tested Core Python."""
    source = Path(stable_version.__file__).read_text()
    ast.parse(source, feature_version=(3, 9))
