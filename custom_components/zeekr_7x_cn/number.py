"""Numbers for Zeekr China: the charge and V2L discharge limits.

Both are read through their own endpoints (the status document has neither) and
written with an RCS command. The charge limit is what `timeToFullyCharged`
counts down to, so changing it moves the Charge Complete estimate.
"""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import ZeekrBaseEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    ents: list[NumberEntity] = []
    for vin in (coordinator.data or {}):
        ents += [ZeekrChargeLimit(coordinator, vin), ZeekrDischargeLimit(coordinator, vin)]
    async_add_entities(ents)


class _ZeekrLimit(ZeekrBaseEntity, NumberEntity):
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER
    _field = ""
    _setting = "1"

    @property
    def native_value(self):
        return self.data.get(self._field)

    async def async_set_native_value(self, value: float) -> None:
        # the cloud takes percent x 10
        await self.send("start", "RCS", [
            {"key": "soc", "value": str(int(value) * 10)},
            {"key": "rcs.setting", "value": self._setting},
            {"key": "altCurrent", "value": "1"},
        ], optimistic={self._field: float(int(value))})


class ZeekrChargeLimit(_ZeekrLimit):
    _attr_translation_key = "charge_limit"
    _attr_icon = "mdi:battery-charging-80"
    _attr_native_min_value = 50
    _attr_native_max_value = 100
    _field = "charge_limit"
    _setting = "1"

    def __init__(self, coordinator, vin):
        super().__init__(coordinator, vin, "charge_limit")


class ZeekrDischargeLimit(_ZeekrLimit):
    """The 5.0.8 app has no dialog for this, so the range is our choice."""

    _attr_translation_key = "v2l_discharge_limit"
    _attr_icon = "mdi:battery-arrow-down"
    _attr_native_min_value = 20
    _attr_native_max_value = 90
    _attr_entity_registry_enabled_default = False
    _field = "v2l_discharge_limit"
    _setting = "2"

    def __init__(self, coordinator, vin):
        super().__init__(coordinator, vin, "v2l_discharge_limit")
