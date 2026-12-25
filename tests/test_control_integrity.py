from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.vz_candy.client.model import WashingMachineStatus
from custom_components.vz_candy.const import (
    DATA_KEY_WRITE_PENDING,
    DOMAIN,
    UNIQUE_ID_WASH_START_BUTTON,
)

from .test_remote_button_guards import _writes
from .test_review_findings import _CBDO, _WRITE_URL, _get_state, _status
from .test_write_entities_washing_machine import _IDLE_JSON, _init_full_control_custom


@pytest.mark.parametrize("reply", [503, " ERROR ", "no get "])
async def test_start_rejection_service_boundary(hass, aioclient_mock, reply):
    entry = await _init_full_control_custom(hass, aioclient_mock, _IDLE_JSON, _CBDO)
    data = hass.data[DOMAIN][entry.entry_id]
    btn = _get_state(hass, "button", UNIQUE_ID_WASH_START_BUTTON, entry.entry_id)
    if reply == 503:
        aioclient_mock.get(_WRITE_URL, status=503, text="PRIVATE_MARKER")
    else:
        aioclient_mock.get(_WRITE_URL, json={"response": reply})
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            "button", "press", {"entity_id": btn.entity_id}, blocking=True
        )
    assert "PRIVATE_MARKER" not in str(err.value)
    assert not data[DATA_KEY_WRITE_PENDING]
    assert len(_writes(aioclient_mock)) == 1


@pytest.mark.parametrize("minutes", [True, False])
def test_negative_remaining_time_rejected(minutes):
    payload = {**_status(1)["statusLavatrice"], "RemTime": "-1"}
    with pytest.raises(ValueError, match="Negative washer remaining time"):
        WashingMachineStatus.from_json(payload, remaining_time_in_minutes=minutes)
