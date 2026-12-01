"""Charge-schedule window edges.

Shown and accepted in the Home Assistant zone; stored by the car on its own
UTC+8 clock. See schedule.py for what that costs around a DST change.
"""
from __future__ import annotations

from datetime import time as dt_time

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import ZeekrBaseEntity
from .schedule import SLOT_IDS


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        ZeekrScheduleTime(coordinator, vin, slot_id, edge)
        for vin in (coordinator.data or {})
        for slot_id in SLOT_IDS
        for edge in ("start", "end")
    )


class ZeekrScheduleTime(ZeekrBaseEntity, TimeEntity):
    _attr_icon = "mdi:clock-outline"

    def __init__(self, coordinator, vin: str, slot_id: int, edge: str) -> None:
        super().__init__(coordinator, vin, f"schedule_{slot_id}_{edge}")
        self._attr_translation_key = f"schedule_{slot_id}_{edge}"
        self._slot_id = slot_id
        self._edge = edge

    @property
    def native_value(self) -> dt_time | None:
        return self.data.get(f"schedule_{self._slot_id}_{self._edge}")

    @property
    def extra_state_attributes(self) -> dict:
        car = self.data.get(f"schedule_{self._slot_id}_{self._edge}_car")
        return {"car_clock_utc8": car.strftime("%H:%M") if car else None}

    async def async_set_value(self, value: dt_time) -> None:
        await self.coordinator.async_set_schedule(
            self._vin, self._slot_id, **{self._edge: value})
