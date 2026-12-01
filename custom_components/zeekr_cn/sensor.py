"""Sensors for Zeekr China (live cloud telemetry via TSP)."""
from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Callable
from datetime import datetime, timezone

from homeassistant.components.sensor import (
    SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE, UnitOfElectricCurrent, UnitOfElectricPotential, UnitOfLength,
    UnitOfPower, UnitOfPressure, UnitOfSpeed, UnitOfTemperature, UnitOfTime,
)
from homeassistant.helpers.entity import EntityCategory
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

    # --- charging -----------------------------------------------------------
    Desc(key="charging_state", name="Charging State", icon="mdi:ev-station",
         device_class=SensorDeviceClass.ENUM,
         options=["disconnected", "waiting_station", "charging", "stopped_station",
                  "stopped_car", "finished", "scheduled", "battery_conditioning",
                  "v2l_connected", "v2l_active"],
         value=lambda d: d.get("charging_state")),
    Desc(key="charge_power", name="Charging Power", native_unit_of_measurement=UnitOfPower.KILO_WATT,
         device_class=SensorDeviceClass.POWER, state_class=SensorStateClass.MEASUREMENT,
         icon="mdi:flash", value=lambda d: d.get("charge_power_kw")),
    Desc(key="charge_voltage", name="Charging Voltage",
         native_unit_of_measurement=UnitOfElectricPotential.VOLT,
         device_class=SensorDeviceClass.VOLTAGE, state_class=SensorStateClass.MEASUREMENT,
         value=lambda d: d.get("charge_voltage")),
    Desc(key="charge_current", name="Charging Current",
         native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
         device_class=SensorDeviceClass.CURRENT, state_class=SensorStateClass.MEASUREMENT,
         value=lambda d: d.get("charge_current")),
    Desc(key="charge_limit", name="Charge Limit", native_unit_of_measurement=PERCENTAGE,
         icon="mdi:battery-charging-80", value=lambda d: d.get("charge_limit")),
    Desc(key="charge_complete_time", name="Charge Complete",
         device_class=SensorDeviceClass.TIMESTAMP, icon="mdi:battery-clock",
         value=lambda d: d.get("charge_complete_time")),
    Desc(key="cold_battery", name="Battery Temperature Level", icon="mdi:snowflake-thermometer",
         value=lambda d: d.get("cold_battery")),

    # --- batteries ----------------------------------------------------------
    Desc(key="battery_12v", name="12V Battery", native_unit_of_measurement=UnitOfElectricPotential.VOLT,
         device_class=SensorDeviceClass.VOLTAGE, state_class=SensorStateClass.MEASUREMENT,
         icon="mdi:car-battery", value=lambda d: d.get("battery_12v")),
    Desc(key="battery_soh", name="Battery Health", native_unit_of_measurement=PERCENTAGE,
         state_class=SensorStateClass.MEASUREMENT, icon="mdi:battery-heart-variant",
         entity_registry_enabled_default=False, value=lambda d: d.get("battery_soh")),

    # --- range / trips ------------------------------------------------------
    Desc(key="range_20soc", name="Range to 20%", native_unit_of_measurement=UnitOfLength.KILOMETERS,
         device_class=SensorDeviceClass.DISTANCE, icon="mdi:map-marker-distance",
         entity_registry_enabled_default=False, value=lambda d: d.get("range_20soc")),
    Desc(key="range_100soc", name="Range at 100%", native_unit_of_measurement=UnitOfLength.KILOMETERS,
         device_class=SensorDeviceClass.DISTANCE, icon="mdi:map-marker-distance",
         entity_registry_enabled_default=False, value=lambda d: d.get("range_100soc")),
    Desc(key="trip_a", name="Trip A", native_unit_of_measurement=UnitOfLength.KILOMETERS,
         device_class=SensorDeviceClass.DISTANCE, icon="mdi:map-marker-path",
         value=lambda d: d.get("trip_a")),
    Desc(key="trip_b", name="Trip Since Parking", native_unit_of_measurement=UnitOfLength.KILOMETERS,
         device_class=SensorDeviceClass.DISTANCE, icon="mdi:map-marker-path",
         value=lambda d: d.get("trip_b")),

    # --- drivetrain / service ----------------------------------------------
    Desc(key="gear", name="Gear", icon="mdi:car-shift-pattern", value=lambda d: d.get("gear")),
    Desc(key="usage_mode", name="Usage Mode", icon="mdi:car-info",
         value=lambda d: d.get("usage_mode")),
    Desc(key="distance_to_service", name="Distance to Service",
         native_unit_of_measurement=UnitOfLength.KILOMETERS, device_class=SensorDeviceClass.DISTANCE,
         icon="mdi:wrench-clock", value=lambda d: d.get("distance_to_service")),
    Desc(key="days_to_service", name="Days to Service", native_unit_of_measurement=UnitOfTime.DAYS,
         icon="mdi:wrench-clock", value=lambda d: d.get("days_to_service")),
    Desc(key="last_update", name="Last Update", device_class=SensorDeviceClass.TIMESTAMP,
         icon="mdi:cloud-clock", entity_category=EntityCategory.DIAGNOSTIC,
         value=lambda d: (datetime.fromtimestamp(d["last_update"] / 1000, tz=timezone.utc)
                          if d.get("last_update") else None)),

    # --- windows (position %) ----------------------------------------------
    *(Desc(key=f"window_pos_{p}", name=f"Window Position {n}",
           native_unit_of_measurement=PERCENTAGE, icon="mdi:car-door",
           entity_registry_enabled_default=False,
           value=(lambda key: lambda d: d.get(key))(f"window_pos_{p}"))
      for p, n in (("fl", "Front-Left"), ("fr", "Front-Right"),
                   ("rl", "Rear-Left"), ("rr", "Rear-Right"))),

    # --- V2L ----------------------------------------------------------------
    Desc(key="v2l_power", name="V2L Power", native_unit_of_measurement=UnitOfPower.WATT,
         device_class=SensorDeviceClass.POWER, state_class=SensorStateClass.MEASUREMENT,
         icon="mdi:power-plug-outline", value=lambda d: d.get("v2l_power_w")),
    Desc(key="v2l_voltage", name="V2L Voltage",
         native_unit_of_measurement=UnitOfElectricPotential.VOLT,
         device_class=SensorDeviceClass.VOLTAGE, entity_registry_enabled_default=False,
         value=lambda d: d.get("v2l_voltage")),
    Desc(key="v2l_current", name="V2L Current",
         native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
         device_class=SensorDeviceClass.CURRENT, entity_registry_enabled_default=False,
         value=lambda d: d.get("v2l_current")),
    Desc(key="v2l_time_to_limit", name="V2L Time to Limit",
         native_unit_of_measurement=UnitOfTime.MINUTES, icon="mdi:timer-sand",
         entity_registry_enabled_default=False, value=lambda d: d.get("v2l_time_to_limit")),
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
