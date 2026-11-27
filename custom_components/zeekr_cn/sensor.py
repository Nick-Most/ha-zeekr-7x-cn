"""Sensors for Zeekr China (live cloud telemetry via TSP)."""
from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Callable

from homeassistant.components.sensor import (
    SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE, UnitOfLength, UnitOfPressure, UnitOfSpeed, UnitOfTemperature, UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import ZeekrBaseEntity


@dataclass(frozen=True, kw_only=True)
class Desc(SensorEntityDescription):
    value: Callable[[dict], object] = lambda d: None


SENSORS: tuple[Desc, ...] = (
    Desc(key="soc", name="Battery", native_unit_of_measurement=PERCENTAGE,
         device_class=SensorDeviceClass.BATTERY, state_class=SensorStateClass.MEASUREMENT,
         value=lambda d: d.get("soc")),
    Desc(key="range", name="Range", native_unit_of_measurement=UnitOfLength.KILOMETERS,
         device_class=SensorDeviceClass.DISTANCE, state_class=SensorStateClass.MEASUREMENT,
         icon="mdi:map-marker-distance", value=lambda d: d.get("range_km")),
    Desc(key="odometer", name="Odometer", native_unit_of_measurement=UnitOfLength.KILOMETERS,
         device_class=SensorDeviceClass.DISTANCE, state_class=SensorStateClass.TOTAL_INCREASING,
         icon="mdi:counter", value=lambda d: d.get("odometer")),
    Desc(key="time_to_full", name="Time to Full", native_unit_of_measurement=UnitOfTime.MINUTES,
         icon="mdi:timer", value=lambda d: d.get("time_to_full_min")),
    Desc(key="consumption", name="Avg Consumption", native_unit_of_measurement="kWh/100km",
         state_class=SensorStateClass.MEASUREMENT, icon="mdi:lightning-bolt",
         value=lambda d: d.get("avg_consumption")),
    Desc(key="speed", name="Speed", native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
         device_class=SensorDeviceClass.SPEED, icon="mdi:speedometer", value=lambda d: d.get("speed")),
    Desc(key="cabin_temp", name="Cabin Temperature",
         native_unit_of_measurement=UnitOfTemperature.CELSIUS, device_class=SensorDeviceClass.TEMPERATURE,
         state_class=SensorStateClass.MEASUREMENT, value=lambda d: d.get("cabin_temp")),
    Desc(key="exterior_temp", name="Exterior Temperature",
         native_unit_of_measurement=UnitOfTemperature.CELSIUS, device_class=SensorDeviceClass.TEMPERATURE,
         state_class=SensorStateClass.MEASUREMENT, value=lambda d: d.get("exterior_temp")),
    Desc(key="charger_state", name="Charger State", icon="mdi:ev-station",
         value=lambda d: d.get("charger_state")),
    Desc(key="power_status", name="Power Status", icon="mdi:engine",
         value=lambda d: d.get("engine_status")),
    Desc(key="tyre_fl", name="Tyre Pressure FL", native_unit_of_measurement=UnitOfPressure.KPA,
         device_class=SensorDeviceClass.PRESSURE, icon="mdi:car-tire-alert", value=lambda d: d.get("tyre_p_fl")),
    Desc(key="tyre_fr", name="Tyre Pressure FR", native_unit_of_measurement=UnitOfPressure.KPA,
         device_class=SensorDeviceClass.PRESSURE, icon="mdi:car-tire-alert", value=lambda d: d.get("tyre_p_fr")),
    Desc(key="tyre_rl", name="Tyre Pressure RL", native_unit_of_measurement=UnitOfPressure.KPA,
         device_class=SensorDeviceClass.PRESSURE, icon="mdi:car-tire-alert", value=lambda d: d.get("tyre_p_rl")),
    Desc(key="tyre_rr", name="Tyre Pressure RR", native_unit_of_measurement=UnitOfPressure.KPA,
         device_class=SensorDeviceClass.PRESSURE, icon="mdi:car-tire-alert", value=lambda d: d.get("tyre_p_rr")),
    Desc(key="tyre_t_fl", name="Tyre Temperature FL", native_unit_of_measurement=UnitOfTemperature.CELSIUS,
         device_class=SensorDeviceClass.TEMPERATURE, state_class=SensorStateClass.MEASUREMENT,
         icon="mdi:thermometer", value=lambda d: d.get("tyre_t_fl")),
    Desc(key="tyre_t_fr", name="Tyre Temperature FR", native_unit_of_measurement=UnitOfTemperature.CELSIUS,
         device_class=SensorDeviceClass.TEMPERATURE, state_class=SensorStateClass.MEASUREMENT,
         icon="mdi:thermometer", value=lambda d: d.get("tyre_t_fr")),
    Desc(key="tyre_t_rl", name="Tyre Temperature RL", native_unit_of_measurement=UnitOfTemperature.CELSIUS,
         device_class=SensorDeviceClass.TEMPERATURE, state_class=SensorStateClass.MEASUREMENT,
         icon="mdi:thermometer", value=lambda d: d.get("tyre_t_rl")),
    Desc(key="tyre_t_rr", name="Tyre Temperature RR", native_unit_of_measurement=UnitOfTemperature.CELSIUS,
         device_class=SensorDeviceClass.TEMPERATURE, state_class=SensorStateClass.MEASUREMENT,
         icon="mdi:thermometer", value=lambda d: d.get("tyre_t_rr")),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        ZeekrSensor(coordinator, vin, desc)
        for vin in (coordinator.data or {})
        for desc in SENSORS
    )


class ZeekrSensor(ZeekrBaseEntity, SensorEntity):
    entity_description: Desc

    def __init__(self, coordinator, vin, desc: Desc) -> None:
        super().__init__(coordinator, vin, desc.key)
        self.entity_description = desc

    @property
    def native_value(self):
        return self.entity_description.value(self.data)
