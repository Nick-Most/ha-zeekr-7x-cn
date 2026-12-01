"""Covers for Zeekr China (windows, sunshade) via RWS."""
from __future__ import annotations

from homeassistant.components.cover import CoverEntity, CoverEntityFeature, CoverDeviceClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import ZeekrBaseEntity


def _target(value):
    return [{"key": "target", "value": value}]


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    ents = []
    for vin in (coordinator.data or {}):
        ents.append(ZeekrWindows(coordinator, vin))
        ents.append(ZeekrSunshade(coordinator, vin))
    async_add_entities(ents)


class _ZeekrCover(ZeekrBaseEntity, CoverEntity):
    _attr_supported_features = CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE
    _target_value = ""

    @property
    def is_closed(self):
        return None

    async def async_open_cover(self, **kwargs):
        await self.send("start", "RWS", _target(self._target_value))

    async def async_close_cover(self, **kwargs):
        await self.send("stop", "RWS", _target(self._target_value))


class ZeekrWindows(_ZeekrCover):
    _attr_translation_key = "windows"
    _attr_device_class = CoverDeviceClass.WINDOW
    _target_value = "window"

    def __init__(self, coordinator, vin):
        super().__init__(coordinator, vin, "windows")

    @property
    def is_closed(self):
        d = self.data
        keys = ("window_open_fl", "window_open_fr", "window_open_rl", "window_open_rr")
        vals = [d.get(k) for k in keys]
        if all(v is None for v in vals):
            return None
        return not any(vals)


class ZeekrSunshade(_ZeekrCover):
    _attr_translation_key = "sunshade"
    _attr_device_class = CoverDeviceClass.SHADE
    _attr_icon = "mdi:window-shutter"
    _target_value = "sunshade"

    def __init__(self, coordinator, vin):
        super().__init__(coordinator, vin, "sunshade")
