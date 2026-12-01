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
    Desc(key="soc", translation_key="soc", native_unit_of_measurement=PERCENTAGE,
         device_class=SensorDeviceClass.BATTERY, state_class=SensorStateClass.MEASUREMENT,
         value=lambda d: d.get("soc")),
    Desc(key="range", translation_key="range", native_unit_of_measurement=UnitOfLength.KILOMETERS,
         device_class=SensorDeviceClass.DISTANCE, state_class=SensorStateClass.MEASUREMENT,
         icon="mdi:map-marker-distance", value=lambda d: d.get("range_km")),
    Desc(key="odometer", translation_key="odometer", native_unit_of_measurement=UnitOfLength.KILOMETERS,
         device_class=SensorDeviceClass.DISTANCE, state_class=SensorStateClass.TOTAL_INCREASING,
         icon="mdi:counter", value=lambda d: d.get("odometer")),
    Desc(key="time_to_full", translation_key="time_to_full", native_unit_of_measurement=UnitOfTime.MINUTES,
         icon="mdi:timer", value=lambda d: d.get("time_to_full_min")),
    Desc(key="consumption", translation_key="consumption", native_unit_of_measurement="kWh/100km",
         state_class=SensorStateClass.MEASUREMENT, icon="mdi:lightning-bolt",
         value=lambda d: d.get("avg_consumption")),
    Desc(key="speed", translation_key="speed", native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
         device_class=SensorDeviceClass.SPEED, icon="mdi:speedometer", value=lambda d: d.get("speed")),
    Desc(key="cabin_temp", translation_key="cabin_temp",
         native_unit_of_measurement=UnitOfTemperature.CELSIUS, device_class=SensorDeviceClass.TEMPERATURE,
         state_class=SensorStateClass.MEASUREMENT, value=lambda d: d.get("cabin_temp")),
    Desc(key="charger_state", translation_key="charger_state", icon="mdi:ev-station",
         value=lambda d: d.get("charger_state")),
    Desc(key="power_status", translation_key="power_status", icon="mdi:engine",
         value=lambda d: d.get("engine_status")),
    Desc(key="tyre_fl", translation_key="tyre_fl", native_unit_of_measurement=UnitOfPressure.KPA,
         # native kPa; HA adds two decimals when it converts to bar, so 0 here
         # is what renders as X.XX bar
         device_class=SensorDeviceClass.PRESSURE, suggested_display_precision=0,
         icon="mdi:car-tire-alert", value=lambda d: d.get("tyre_p_fl")),
    Desc(key="tyre_fr", translation_key="tyre_fr", native_unit_of_measurement=UnitOfPressure.KPA,
         # native kPa; HA adds two decimals when it converts to bar, so 0 here
         # is what renders as X.XX bar
         device_class=SensorDeviceClass.PRESSURE, suggested_display_precision=0,
         icon="mdi:car-tire-alert", value=lambda d: d.get("tyre_p_fr")),
    Desc(key="tyre_rl", translation_key="tyre_rl", native_unit_of_measurement=UnitOfPressure.KPA,
         # native kPa; HA adds two decimals when it converts to bar, so 0 here
         # is what renders as X.XX bar
         device_class=SensorDeviceClass.PRESSURE, suggested_display_precision=0,
         icon="mdi:car-tire-alert", value=lambda d: d.get("tyre_p_rl")),
    Desc(key="tyre_rr", translation_key="tyre_rr", native_unit_of_measurement=UnitOfPressure.KPA,
         # native kPa; HA adds two decimals when it converts to bar, so 0 here
         # is what renders as X.XX bar
         device_class=SensorDeviceClass.PRESSURE, suggested_display_precision=0,
         icon="mdi:car-tire-alert", value=lambda d: d.get("tyre_p_rr")),
    Desc(key="tyre_t_fl", translation_key="tyre_t_fl", native_unit_of_measurement=UnitOfTemperature.CELSIUS,
         device_class=SensorDeviceClass.TEMPERATURE, state_class=SensorStateClass.MEASUREMENT,
         suggested_display_precision=2, icon="mdi:thermometer", value=lambda d: d.get("tyre_t_fl")),
    Desc(key="tyre_t_fr", translation_key="tyre_t_fr", native_unit_of_measurement=UnitOfTemperature.CELSIUS,
         device_class=SensorDeviceClass.TEMPERATURE, state_class=SensorStateClass.MEASUREMENT,
         suggested_display_precision=2, icon="mdi:thermometer", value=lambda d: d.get("tyre_t_fr")),
    Desc(key="tyre_t_rl", translation_key="tyre_t_rl", native_unit_of_measurement=UnitOfTemperature.CELSIUS,
         device_class=SensorDeviceClass.TEMPERATURE, state_class=SensorStateClass.MEASUREMENT,
         suggested_display_precision=2, icon="mdi:thermometer", value=lambda d: d.get("tyre_t_rl")),
    Desc(key="tyre_t_rr", translation_key="tyre_t_rr", native_unit_of_measurement=UnitOfTemperature.CELSIUS,
         device_class=SensorDeviceClass.TEMPERATURE, state_class=SensorStateClass.MEASUREMENT,
         suggested_display_precision=2, icon="mdi:thermometer", value=lambda d: d.get("tyre_t_rr")),

    # --- charging -----------------------------------------------------------
    Desc(key="charging_state", translation_key="charging_state", icon="mdi:ev-station",
         device_class=SensorDeviceClass.ENUM,
         options=["disconnected", "waiting_station", "charging", "stopped_station",
                  "stopped_car", "finished", "scheduled", "battery_conditioning",
                  "v2l_connected", "v2l_active"],
         value=lambda d: d.get("charging_state")),
    Desc(key="charge_power", translation_key="charge_power", native_unit_of_measurement=UnitOfPower.KILO_WATT,
         device_class=SensorDeviceClass.POWER, state_class=SensorStateClass.MEASUREMENT,
         icon="mdi:flash", value=lambda d: d.get("charge_power_kw")),
    Desc(key="charge_voltage", translation_key="charge_voltage",
         native_unit_of_measurement=UnitOfElectricPotential.VOLT,
         device_class=SensorDeviceClass.VOLTAGE, state_class=SensorStateClass.MEASUREMENT,
         value=lambda d: d.get("charge_voltage")),
    Desc(key="charge_current", translation_key="charge_current",
         native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
         device_class=SensorDeviceClass.CURRENT, state_class=SensorStateClass.MEASUREMENT,
         value=lambda d: d.get("charge_current")),
    Desc(key="charge_limit", translation_key="charge_limit", native_unit_of_measurement=PERCENTAGE,
         icon="mdi:battery-charging-80", value=lambda d: d.get("charge_limit")),
    Desc(key="charge_complete_time", translation_key="charge_complete_time",
         device_class=SensorDeviceClass.TIMESTAMP, icon="mdi:battery-clock",
         value=lambda d: d.get("charge_complete_time")),
    Desc(key="charge_speed", translation_key="charge_speed", native_unit_of_measurement="km/h",
         state_class=SensorStateClass.MEASUREMENT, icon="mdi:speedometer-medium",
         value=lambda d: d.get("charge_speed_kmh")),
    Desc(key="dc_pile_voltage", translation_key="dc_pile_voltage",
         native_unit_of_measurement=UnitOfElectricPotential.VOLT,
         device_class=SensorDeviceClass.VOLTAGE, entity_registry_enabled_default=False,
         value=lambda d: d.get("dc_pile_voltage")),
    Desc(key="dc_pile_current", translation_key="dc_pile_current",
         native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
         device_class=SensorDeviceClass.CURRENT, entity_registry_enabled_default=False,
         value=lambda d: d.get("dc_pile_current")),
    Desc(key="cold_battery", translation_key="cold_battery", icon="mdi:snowflake-thermometer",
         value=lambda d: d.get("cold_battery")),

    # --- batteries ----------------------------------------------------------
    Desc(key="battery_12v", translation_key="battery_12v", native_unit_of_measurement=UnitOfElectricPotential.VOLT,
         device_class=SensorDeviceClass.VOLTAGE, state_class=SensorStateClass.MEASUREMENT,
         icon="mdi:car-battery", value=lambda d: d.get("battery_12v")),
    Desc(key="battery_soh", translation_key="battery_soh", native_unit_of_measurement=PERCENTAGE,
         state_class=SensorStateClass.MEASUREMENT, icon="mdi:battery-heart-variant",
         entity_registry_enabled_default=False, value=lambda d: d.get("battery_soh")),

    # --- range / trips ------------------------------------------------------
    Desc(key="range_20soc", translation_key="range_20soc", native_unit_of_measurement=UnitOfLength.KILOMETERS,
         device_class=SensorDeviceClass.DISTANCE, icon="mdi:map-marker-distance",
         entity_registry_enabled_default=False, value=lambda d: d.get("range_20soc")),
    Desc(key="range_100soc", translation_key="range_100soc", native_unit_of_measurement=UnitOfLength.KILOMETERS,
         device_class=SensorDeviceClass.DISTANCE, icon="mdi:map-marker-distance",
         entity_registry_enabled_default=False, value=lambda d: d.get("range_100soc")),
    Desc(key="trip_a", translation_key="trip_a", native_unit_of_measurement=UnitOfLength.KILOMETERS,
         device_class=SensorDeviceClass.DISTANCE, icon="mdi:map-marker-path",
         value=lambda d: d.get("trip_a")),
    Desc(key="trip_b", translation_key="trip_b", native_unit_of_measurement=UnitOfLength.KILOMETERS,
         device_class=SensorDeviceClass.DISTANCE, icon="mdi:map-marker-path",
         value=lambda d: d.get("trip_b")),

    # --- drivetrain / service ----------------------------------------------
    Desc(key="gear", translation_key="gear", icon="mdi:car-shift-pattern", value=lambda d: d.get("gear")),
    Desc(key="usage_mode", translation_key="usage_mode", icon="mdi:car-info",
         value=lambda d: d.get("usage_mode")),
    Desc(key="distance_to_service", translation_key="distance_to_service",
         native_unit_of_measurement=UnitOfLength.KILOMETERS, device_class=SensorDeviceClass.DISTANCE,
         icon="mdi:wrench-clock", value=lambda d: d.get("distance_to_service")),
    Desc(key="days_to_service", translation_key="days_to_service", native_unit_of_measurement=UnitOfTime.DAYS,
         icon="mdi:wrench-clock", value=lambda d: d.get("days_to_service")),
    Desc(key="last_update", translation_key="last_update", device_class=SensorDeviceClass.TIMESTAMP,
         icon="mdi:cloud-clock", entity_category=EntityCategory.DIAGNOSTIC,
         value=lambda d: (datetime.fromtimestamp(d["last_update"] / 1000, tz=timezone.utc)
                          if d.get("last_update") else None)),

    # --- windows (position %) ----------------------------------------------
    *(Desc(key=f"window_pos_{p}", translation_key=f"window_pos_{p}",
           native_unit_of_measurement=PERCENTAGE, icon="mdi:car-door",
           entity_registry_enabled_default=False,
           value=(lambda key: lambda d: d.get(key))(f"window_pos_{p}"))
      for p, n in (("fl", "Front-Left"), ("fr", "Front-Right"),
                   ("rl", "Rear-Left"), ("rr", "Rear-Right"))),

    # --- V2L ----------------------------------------------------------------
    Desc(key="v2l_power", translation_key="v2l_power", native_unit_of_measurement=UnitOfPower.WATT,
         device_class=SensorDeviceClass.POWER, state_class=SensorStateClass.MEASUREMENT,
         icon="mdi:power-plug-outline", value=lambda d: d.get("v2l_power_w")),
    Desc(key="v2l_voltage", translation_key="v2l_voltage",
         native_unit_of_measurement=UnitOfElectricPotential.VOLT,
         device_class=SensorDeviceClass.VOLTAGE, entity_registry_enabled_default=False,
         value=lambda d: d.get("v2l_voltage")),
    Desc(key="v2l_current", translation_key="v2l_current",
         native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
         device_class=SensorDeviceClass.CURRENT, entity_registry_enabled_default=False,
         value=lambda d: d.get("v2l_current")),
    Desc(key="v2l_time_to_limit", translation_key="v2l_time_to_limit",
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
