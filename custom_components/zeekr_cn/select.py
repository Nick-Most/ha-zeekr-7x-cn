"""Seat heat / vent level selects for Zeekr China (serviceId ZAF)."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import ZeekrBaseEntity

OPTIONS = ["off", "low", "medium", "high"]
OPTION_TO_LEVEL = {"off": 0, "low": 1, "medium": 2, "high": 3}
SEAT_DURATION = 15

# (key, name, ZAF service code, is_heat)
SEATS = (
    ("seat_heat_fl", "Seat Heat Front-Left", "SH.11", True),
    ("seat_heat_fr", "Seat Heat Front-Right", "SH.19", True),
    ("seat_heat_rl", "Seat Heat Rear-Left", "SH.21", True),
    ("seat_heat_rr", "Seat Heat Rear-Right", "SH.29", True),
    ("seat_vent_fl", "Seat Vent Front-Left", "SV.11", False),
    ("seat_vent_fr", "Seat Vent Front-Right", "SV.19", False),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        ZeekrSeatSelect(coordinator, vin, *spec)
        for vin in (coordinator.data or {})
        for spec in SEATS
    )


class ZeekrSeatSelect(ZeekrBaseEntity, SelectEntity):
    _attr_options = OPTIONS

    def __init__(self, coordinator, vin, key, name, code, is_heat):
        super().__init__(coordinator, vin, key)
        self._attr_translation_key = key
        self._code = code
        self._attr_icon = "mdi:car-seat-heater" if is_heat else "mdi:car-seat-cooler"
        self._current = "off"

    @property
    def current_option(self):
        # the status payload's per-seat level isn't reliably decoded; track optimistically
        return self._current

    async def async_select_option(self, option: str) -> None:
        level = OPTION_TO_LEVEL.get(option, 0)
        if level > 0:
            params = [
                {"key": self._code, "value": "true"},
                {"key": f"{self._code}.level", "value": str(level)},
                {"key": f"{self._code}.duration", "value": str(SEAT_DURATION)},
            ]
        else:
            params = [{"key": self._code, "value": "false"}]
        await self.send("start", "ZAF", params)
        self._current = option
        self.async_write_ha_state()
