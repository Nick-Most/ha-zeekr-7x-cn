"""Switches for Zeekr China (A/C, defrost, steering-wheel heat, sentry, charging)."""
from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import ZeekrBaseEntity

STEERING_WHEEL_DURATION = 15


def _sp(*pairs):
    return [{"key": k, "value": v} for k, v in pairs]


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    ents = []
    for vin in (coordinator.data or {}):
        ents += [
            ZeekrDefrostSwitch(coordinator, vin),
            ZeekrSteeringWheelHeatSwitch(coordinator, vin),
            ZeekrSentrySwitch(coordinator, vin),
            ZeekrChargingSwitch(coordinator, vin),
        ]
    async_add_entities(ents)


class ZeekrDefrostSwitch(ZeekrBaseEntity, SwitchEntity):
    _attr_name = "Defrost"
    _attr_icon = "mdi:car-defrost-front"

    def __init__(self, coordinator, vin):
        super().__init__(coordinator, vin, "defrost")

    @property
    def is_on(self):
        return self.data.get("defrost_on")

    async def async_turn_on(self, **kwargs):
        await self.send("start", "ZAF", _sp(("DF", "true"), ("DF.level", "2")),
                        optimistic={"defrost_on": True})

    async def async_turn_off(self, **kwargs):
        await self.send("start", "ZAF", _sp(("DF", "false")), optimistic={"defrost_on": False})


class ZeekrSteeringWheelHeatSwitch(ZeekrBaseEntity, SwitchEntity):
    _attr_name = "Steering Wheel Heat"
    _attr_icon = "mdi:steering"

    def __init__(self, coordinator, vin):
        super().__init__(coordinator, vin, "steering_wheel_heat")

    @property
    def is_on(self):
        return self.data.get("steering_wheel_heat_on")

    async def async_turn_on(self, **kwargs):
        await self.send(
            "start", "ZAF",
            _sp(("SW", "true"), ("SW.duration", str(STEERING_WHEEL_DURATION)), ("SW.level", "3")),
            optimistic={"steering_wheel_heat_on": True},
        )

    async def async_turn_off(self, **kwargs):
        await self.send("start", "ZAF", _sp(("SW", "false")),
                        optimistic={"steering_wheel_heat_on": False})


class ZeekrSentrySwitch(ZeekrBaseEntity, SwitchEntity):
    _attr_name = "Sentry Mode"
    _attr_icon = "mdi:cctv"

    def __init__(self, coordinator, vin):
        super().__init__(coordinator, vin, "sentry")

    @property
    def is_on(self):
        return None  # no reliable status field

    async def async_turn_on(self, **kwargs):
        await self.send("start", "RSM", _sp(("rsm", "6")))

    async def async_turn_off(self, **kwargs):
        await self.send("stop", "RSM", _sp(("rsm", "0")))


class ZeekrChargingSwitch(ZeekrBaseEntity, SwitchEntity):
    _attr_name = "Charging"
    _attr_icon = "mdi:ev-station"

    def __init__(self, coordinator, vin):
        super().__init__(coordinator, vin, "charging_switch")

    @property
    def is_on(self):
        return self.data.get("is_charging")

    async def async_turn_on(self, **kwargs):
        await self.send("start", "RCS", _sp(("rcs.restart", "1")))

    async def async_turn_off(self, **kwargs):
        await self.send("stop", "RCS", _sp(("rcs.terminate", "1")))
