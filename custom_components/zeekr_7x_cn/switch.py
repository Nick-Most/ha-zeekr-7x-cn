"""Switches for Zeekr China (A/C, defrost, steering-wheel heat, sentry, charging)."""
from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import ZeekrBaseEntity
from .schedule import SLOT_IDS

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
            ZeekrBatteryPreconditioningSwitch(coordinator, vin),
            ZeekrV2LSwitch(coordinator, vin),
        ]
        ents += [ZeekrScheduleSwitch(coordinator, vin, i) for i in SLOT_IDS]
    async_add_entities(ents)


class ZeekrDefrostSwitch(ZeekrBaseEntity, SwitchEntity):
    _attr_translation_key = "defrost"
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
    _attr_translation_key = "steering_wheel_heat"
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
    _attr_translation_key = "sentry"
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


class ZeekrBatteryPreconditioningSwitch(ZeekrBaseEntity, SwitchEntity):
    """ZAN is sent with no `setting` block at all, unlike every other service."""

    _attr_translation_key = "battery_preconditioning"
    _attr_icon = "mdi:heat-wave"

    def __init__(self, coordinator, vin):
        super().__init__(coordinator, vin, "battery_preconditioning")

    @property
    def is_on(self):
        return self.data.get("battery_preheating")

    async def async_turn_on(self, **kwargs):
        await self.send("start", "ZAN", None, optimistic={"battery_preheating": True})

    async def async_turn_off(self, **kwargs):
        await self.send("stop", "ZAN", None, optimistic={"battery_preheating": False})


class ZeekrV2LSwitch(ZeekrBaseEntity, SwitchEntity):
    """Needs the V2L adapter plugged in (connector 5/7); otherwise the car refuses."""

    _attr_translation_key = "v2l"
    _attr_icon = "mdi:power-plug-outline"

    def __init__(self, coordinator, vin):
        super().__init__(coordinator, vin, "v2l")

    @property
    def is_on(self):
        return self.data.get("v2l_delivering")

    async def async_turn_on(self, **kwargs):
        await self.send("start", "RCS", _sp(("rcs.restart", "2")))

    async def async_turn_off(self, **kwargs):
        await self.send("stop", "RCS", _sp(("rcs.terminate", "2")))


class ZeekrScheduleSwitch(ZeekrBaseEntity, SwitchEntity):
    """One charge window. Enabling it makes the car charge only inside it."""

    _attr_icon = "mdi:calendar-clock"

    def __init__(self, coordinator, vin, slot_id: int):
        super().__init__(coordinator, vin, f"charge_schedule_{slot_id}")
        self._attr_translation_key = f"charge_schedule_{slot_id}"
        self._slot_id = slot_id

    @property
    def is_on(self):
        return self.data.get(f"schedule_{self._slot_id}_enabled")

    @property
    def extra_state_attributes(self) -> dict:
        start = self.data.get(f"schedule_{self._slot_id}_start")
        end = self.data.get(f"schedule_{self._slot_id}_end")
        start_car = self.data.get(f"schedule_{self._slot_id}_start_car")
        end_car = self.data.get(f"schedule_{self._slot_id}_end_car")
        fmt = lambda v: v.strftime("%H:%M") if v else None  # noqa: E731
        return {"start": fmt(start), "end": fmt(end),
                "start_car_utc8": fmt(start_car), "end_car_utc8": fmt(end_car)}

    async def async_turn_on(self, **kwargs):
        await self.coordinator.async_set_schedule(self._vin, self._slot_id, enabled=True)

    async def async_turn_off(self, **kwargs):
        await self.coordinator.async_set_schedule(self._vin, self._slot_id, enabled=False)


class ZeekrChargingSwitch(ZeekrBaseEntity, SwitchEntity):
    _attr_translation_key = "charging_switch"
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
