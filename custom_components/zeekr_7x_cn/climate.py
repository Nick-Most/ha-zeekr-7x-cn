"""Cabin climate (A/C) for Zeekr China via GW3 remote control (serviceId ZAF).

Command shape (verified live, command accepted 000000 on the shared account):
  POST /ms-remote-control/v1.0/remoteControl/control
  {command:"start", serviceId:"ZAF", setting:{serviceParameters:[
     {key:"AC", value:"true"|"false"}, {key:"AC.temp", value:"22.0"}, {key:"AC.duration", value:"15"}]}}
Turning off is command "start" with AC=false (there is no "stop" command). The car
auto-stops after AC.duration minutes and never echoes the remote setpoint back, so the
target temperature is tracked optimistically.
"""
from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity, ClimateEntityFeature, HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ZeekrCoordinator

DEFAULT_TEMP = 22.0
DEFAULT_DURATION = 15


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: ZeekrCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(ZeekrClimate(coordinator, vin) for vin in (coordinator.data or {}))


class ZeekrClimate(CoordinatorEntity[ZeekrCoordinator], ClimateEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "climate"
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = 0.5
    _attr_min_temp = 16.0
    _attr_max_temp = 32.0
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT_COOL]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )

    def __init__(self, coordinator: ZeekrCoordinator, vin: str) -> None:
        super().__init__(coordinator)
        self._vin = vin
        self._attr_unique_id = f"{vin}_climate"
        self._target_temp = DEFAULT_TEMP
        meta = (coordinator.data.get(vin) or {}).get("meta", {})
        self._attr_device_info = {
            "identifiers": {(DOMAIN, vin)},
            "name": f"Zeekr {meta.get('nickname') or vin}",
            "manufacturer": "Zeekr", "model": meta.get("model") or "7X",
        }

    def _d(self) -> dict:
        return (self.coordinator.data or {}).get(self._vin) or {}

    @property
    def current_temperature(self):
        return self._d().get("cabin_temp")

    @property
    def target_temperature(self):
        return self._d().get("ac_temp", self._target_temp)

    @property
    def hvac_mode(self) -> HVACMode:
        return HVACMode.HEAT_COOL if self._d().get("ac_on") else HVACMode.OFF

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode == HVACMode.OFF:
            await self.coordinator.async_set_climate(self._vin, enabled=False)
        else:
            await self.coordinator.async_set_climate(
                self._vin, enabled=True, temperature=self.target_temperature,
                duration=DEFAULT_DURATION,
            )

    async def async_set_temperature(self, **kwargs: Any) -> None:
        temp = kwargs.get(ATTR_TEMPERATURE)
        if temp is None:
            return
        self._target_temp = float(temp)
        # push immediately if the AC is already running, else just remember it
        if self._d().get("ac_on"):
            await self.coordinator.async_set_climate(
                self._vin, enabled=True, temperature=float(temp), duration=DEFAULT_DURATION,
            )
        else:
            d = self._d()
            if d:
                d["ac_temp"] = float(temp)
            self.async_write_ha_state()

    async def async_turn_on(self) -> None:
        await self.async_set_hvac_mode(HVACMode.HEAT_COOL)

    async def async_turn_off(self) -> None:
        await self.async_set_hvac_mode(HVACMode.OFF)
