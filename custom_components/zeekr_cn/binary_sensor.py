"""Binary sensors for Zeekr China (doors, windows, closures, charging)."""
from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass as DC, BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import ZeekrBaseEntity

# (key, name, data_field, device_class)
BINARY = (
    ("charging", "Charging", "is_charging", DC.BATTERY_CHARGING),
    ("plugged_in", "Plugged In", "is_plugged_in", DC.PLUG),
    ("door_fl", "Door Front-Left", "door_open_fl", DC.DOOR),
    ("door_fr", "Door Front-Right", "door_open_fr", DC.DOOR),
    ("door_rl", "Door Rear-Left", "door_open_rl", DC.DOOR),
    ("door_rr", "Door Rear-Right", "door_open_rr", DC.DOOR),
    ("trunk", "Trunk", "trunk_open", DC.DOOR),
    ("frunk", "Frunk", "frunk_open", DC.DOOR),
    ("window_fl", "Window Front-Left", "window_open_fl", DC.WINDOW),
    ("window_fr", "Window Front-Right", "window_open_fr", DC.WINDOW),
    ("window_rl", "Window Rear-Left", "window_open_rl", DC.WINDOW),
    ("window_rr", "Window Rear-Right", "window_open_rr", DC.WINDOW),
    ("sunroof", "Sunroof", "sunroof_open", DC.WINDOW),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        ZeekrBinary(coordinator, vin, *spec)
        for vin in (coordinator.data or {})
        for spec in BINARY
    )


class ZeekrBinary(ZeekrBaseEntity, BinarySensorEntity):
    def __init__(self, coordinator, vin, key, name, field, device_class) -> None:
        super().__init__(coordinator, vin, key)
        self._attr_name = name
        self._field = field
        self._attr_device_class = device_class

    @property
    def is_on(self):
        d = self.data
        # LOCK device_class: on == unlocked. We store central_locked, so invert.
        if self._field == "central_locked_inv":
            return not bool(d.get("central_locked"))
        return bool(d.get(self._field))
