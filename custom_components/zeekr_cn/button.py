"""Buttons for Zeekr China (flash, horn+flash, find-car, refresh)."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import ZeekrBaseEntity

# (key, name, icon, command, service_id, params)
BUTTONS = (
    ("flash", "Flash Lights", "mdi:car-light-alert", "start", "RHL",
     [{"key": "rhl", "value": "light-flash"}]),
    ("honk_flash", "Horn & Flash", "mdi:bullhorn", "start", "RHL",
     [{"key": "rhl", "value": "horn-light-flash"}]),
    ("parking_comfort_off", "Parking Comfort Off", "mdi:car-seat-cooler", "stop", "PCM",
     [{"key": "parking_comfortable", "value": "false"}]),
    # climate burst — one ZAF each, 15 min like the app
    ("rapid_warm", "Rapid Warm-Up", "mdi:fire", "start", "ZAF",
     [{"key": "RW", "value": "true"}, {"key": "RW.duration", "value": "15"}]),
    ("rapid_cool", "Rapid Cool-Down", "mdi:snowflake", "start", "ZAF",
     [{"key": "RC", "value": "true"}, {"key": "RC.duration", "value": "15"}]),
    # the trunk lock only; the lid does not lift
    ("unlock_trunk", "Unlock Trunk", "mdi:car-back", "start", "RDU",
     [{"key": "target", "value": "trunk"}]),
    # all four windows to a ~8% gap; close them with the Windows cover
    ("windows_vent", "Windows Ventilation", "mdi:car-door", "start", "RWS",
     [{"key": "target", "value": "ventilate"}]),
    # honours the car's "driver door only" setting; not verified live upstream
    ("unlock_driver", "Unlock Driver Door", "mdi:car-door-lock", "start", "RDU",
     [{"key": "door", "value": "front-left"}]),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    ents = []
    for vin in (coordinator.data or {}):
        ents += [ZeekrButton(coordinator, vin, *spec) for spec in BUTTONS]
        ents.append(ZeekrRefreshButton(coordinator, vin))
    async_add_entities(ents)


class ZeekrButton(ZeekrBaseEntity, ButtonEntity):
    def __init__(self, coordinator, vin, key, name, icon, command, service_id, params):
        super().__init__(coordinator, vin, key)
        self._attr_translation_key = key
        self._attr_icon = icon
        self._command = command
        self._service_id = service_id
        self._params = params

    async def async_press(self) -> None:
        await self.send(self._command, self._service_id, self._params)


class ZeekrRefreshButton(ZeekrBaseEntity, ButtonEntity):
    _attr_translation_key = "refresh"
    _attr_icon = "mdi:refresh"

    def __init__(self, coordinator, vin):
        super().__init__(coordinator, vin, "refresh")

    async def async_press(self) -> None:
        await self.coordinator.async_request_refresh()
