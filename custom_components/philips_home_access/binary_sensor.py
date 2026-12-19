"""Read-only lock state for regions where the lock cannot be operated remotely.

Home Assistant's lock dialog always offers lock/unlock, which only errors in those
regions. This sensor (device class lock) shows the same bolt state without controls.
"""
import logging

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN
from .state import lock_state

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, entry, async_add_entities):
    api = hass.data[DOMAIN][entry.entry_id]
    devices = await hass.async_add_executor_job(api.get_devices)
    locks = [d for d in devices if d.get("deviceType") == "LOCK" and d.get("wifiSN")]
    async_add_entities([PhilipsHomeAccessLockState(api, d) for d in locks], update_before_add=True)


class PhilipsHomeAccessLockState(BinarySensorEntity):
    _attr_should_poll = True
    _attr_device_class = BinarySensorDeviceClass.LOCK  # on = unlocked, off = locked

    def __init__(self, api, device_data):
        self._api = api
        self._esn = device_data["wifiSN"]
        name = device_data.get("lockNickname", "Lock")
        self._attr_name = f"{name} Lock state"
        self._attr_unique_id = f"philips_{self._esn}_lock_state"
        self._attr_is_on = None
        self._attr_available = True
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self._esn)},
            name=name,
            manufacturer="Philips",
            model=device_data.get("productModel", "Lock"),
            sw_version=device_data.get("lockSoftwareVersion"),
        )

    async def async_update(self):
        try:
            devices = await self.hass.async_add_executor_job(self._api.get_devices)
        except Exception as err:
            _LOGGER.debug("lock state: update failed for %s: %r", self._api._mask(self._esn), err)
            self._attr_available = False
            return
        for device in devices:
            if device.get("wifiSN") == self._esn:
                self._attr_available, locked = lock_state(device)
                self._attr_is_on = None if locked is None else not locked
                return
        # Missing from the list (e.g. expired session): don't keep showing a stale state.
        self._attr_available = False
