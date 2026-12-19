"""State-only regions (PhilipsSingapore): read-only lock state, no commands sent."""
from unittest.mock import patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.philips_home_access import _platforms
from custom_components.philips_home_access.const import DOMAIN
from custom_components.philips_home_access.state import lock_state

ESN = "W720TESTESN"


class FakeAPI:
    """Stands in for the cloud client; records any command that would be sent."""

    def __init__(self, username, password, region_code):
        self.region_code = region_code
        self.device_list_code = 200
        self.device = {"wifiSN": ESN, "lockNickname": "Üst Kapı", "deviceType": "LOCK",
                       "productModel": "306MP", "openStatus": 1, "online": 1, "power": 43, "rssi": -55}
        self.commands = []

    def login(self):
        return True

    def get_devices(self):
        return [dict(self.device)]

    def set_lock_state(self, esn, lock_it):
        self.commands.append((esn, lock_it))
        return {"code": 200}

    def _mask(self, value, keep=4):
        return "***"


async def _setup(hass, region):
    for component in ("homeassistant", "persistent_notification"):
        assert await async_setup_component(hass, component, {})
    entry = MockConfigEntry(domain=DOMAIN, data={"username": "u", "password": "p", "region": region})
    entry.add_to_hass(hass)
    with patch("custom_components.philips_home_access.api.PhilipsHomeAccessAPI", FakeAPI):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry, hass.data[DOMAIN][entry.entry_id]


@pytest.mark.parametrize("device, expected", [
    ({"openStatus": 1, "online": 1}, (True, True)),
    ({"openStatus": "2", "online": "1"}, (True, False)),
    ({"openStatus": 1, "online": 0}, (False, True)),
    ({"openStatus": 1, "online": "0"}, (False, True)),
    ({"openStatus": 3}, (True, None)),
    ({}, (True, None)),
])
def test_lock_state(device, expected):
    assert lock_state(device) == expected


def test_platforms():
    def entry(region):
        return MockConfigEntry(domain=DOMAIN, data={"region": region})

    assert _platforms(entry("PhilipsSingapore")) == ["lock", "sensor", "binary_sensor"]
    assert _platforms(entry("PhilipsNorthAmerica")) == ["lock", "sensor", "switch", "number"]


async def test_singapore_has_read_only_twin(hass):
    entry, api = await _setup(hass, "PhilipsSingapore")

    assert hass.states.get("lock.ust_kapi").state == "locked"
    twin = hass.states.get("binary_sensor.ust_kapi_lock_state")
    assert twin.state == "off"  # device class lock: off = locked
    assert twin.attributes["device_class"] == "lock"

    api.device["openStatus"] = 2
    for entity_id in ("lock.ust_kapi", "binary_sensor.ust_kapi_lock_state"):
        await hass.services.async_call("homeassistant", "update_entity", {"entity_id": entity_id}, blocking=True)
    assert hass.states.get("lock.ust_kapi").state == "unlocked"
    assert hass.states.get("binary_sensor.ust_kapi_lock_state").state == "on"

    api.device["online"] = 0
    await hass.services.async_call(
        "homeassistant", "update_entity", {"entity_id": "binary_sensor.ust_kapi_lock_state"}, blocking=True)
    assert hass.states.get("binary_sensor.ust_kapi_lock_state").state == "unavailable"

    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("service", ["lock", "unlock"])
async def test_singapore_sends_no_command(hass, service):
    _, api = await _setup(hass, "PhilipsSingapore")

    with pytest.raises(HomeAssistantError, match="state only"):
        await hass.services.async_call("lock", service, {"entity_id": "lock.ust_kapi"}, blocking=True)
    assert api.commands == []
    assert hass.states.get("lock.ust_kapi").state == "locked"


async def test_north_america_unchanged(hass):
    with patch("custom_components.philips_home_access.switch.async_setup_entry", return_value=True), \
            patch("custom_components.philips_home_access.number.async_setup_entry", return_value=True):
        _, api = await _setup(hass, "PhilipsNorthAmerica")

    assert hass.states.get("binary_sensor.ust_kapi_lock_state") is None
    await hass.services.async_call("lock", "unlock", {"entity_id": "lock.ust_kapi"}, blocking=True)
    assert api.commands == [(ESN, False)]
    assert hass.states.get("lock.ust_kapi").state == "unlocked"
