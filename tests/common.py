from homeassistant.const import CONF_IP_ADDRESS, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant.common import MockConfigEntry

from custom_components.vz_candy import CONF_KEY_USE_ENCRYPTION, DOMAIN

TEST_IP = "192.168.0.66"


def device_properties(info):
    """Read the fields from either Home Assistant DeviceInfo representation."""
    return info if isinstance(info, dict) else info.as_dict()


def device_for_entry(
    registry: dr.DeviceRegistry, entry_id: str
) -> dr.DeviceEntry | None:
    """Find the Candy device registered to the given config entry."""
    identifier = (DOMAIN, entry_id)
    get_by_identifier = getattr(registry, "async_get_device_by_identifier", None)
    if get_by_identifier is not None:
        return get_by_identifier(identifier, entry_id)

    device = registry.async_get_device(identifiers={identifier})
    if device is not None and entry_id in device.config_entries:
        return device
    return None


async def init_integration(
    hass: HomeAssistant,
    aioclient_mock,
    status_response: str,
    statistics_response: str | None = None,
    extra_config_data: dict | None = None,
) -> MockConfigEntry:
    base_data = {
        "device_model": "CBDO485TWME/1-S",
        "interface_type": "3D_DUAL",
        "is_washer_dryer": True,
        CONF_IP_ADDRESS: "192.168.0.66",
        CONF_KEY_USE_ENCRYPTION: False,
        CONF_PASSWORD: "",
    }
    if extra_config_data:
        base_data.update(extra_config_data)

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="123-456",
        data=base_data,
    )

    aioclient_mock.get(
        f"http://{TEST_IP}/http-read.json?encrypted=0", text=status_response
    )
    if statistics_response is not None:
        aioclient_mock.get(
            f"http://{TEST_IP}/http-prepareStatistics.json?encrypted=0",
            text='{"response":"SUCCESS"}',
        )
        aioclient_mock.get(
            f"http://{TEST_IP}/http-getStatistics.json?encrypted=0",
            text=statistics_response,
        )

    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
