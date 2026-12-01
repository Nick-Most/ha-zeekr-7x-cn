"""Device tracker for Zeekr China (vehicle GPS location)."""
from __future__ import annotations

from homeassistant.components.device_tracker import TrackerEntity, SourceType
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ZeekrCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: ZeekrCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(ZeekrTracker(coordinator, vin) for vin in (coordinator.data or {}))


class ZeekrTracker(CoordinatorEntity[ZeekrCoordinator], TrackerEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "location"
    _attr_icon = "mdi:car"

    def __init__(self, coordinator, vin: str) -> None:
        super().__init__(coordinator)
        self._vin = vin
        self._attr_unique_id = f"{vin}_location"
        meta = (coordinator.data.get(vin) or {}).get("meta", {})
        self._attr_device_info = {
            "identifiers": {(DOMAIN, vin)},
            "name": f"Zeekr 7X {meta.get('nickname') or vin}",
            "manufacturer": "Zeekr", "model": meta.get("model") or "7X",
        }

    def _d(self):
        return (self.coordinator.data or {}).get(self._vin) or {}

    @property
    def source_type(self) -> SourceType:
        return SourceType.GPS

    @property
    def latitude(self):
        return self._d().get("latitude")

    @property
    def longitude(self):
        return self._d().get("longitude")
