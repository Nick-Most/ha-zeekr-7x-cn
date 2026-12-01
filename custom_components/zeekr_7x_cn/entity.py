"""Shared base entity for Zeekr China."""
from __future__ import annotations

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ZeekrCoordinator


class ZeekrBaseEntity(CoordinatorEntity[ZeekrCoordinator]):
    """Common device wiring + per-VIN data access."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: ZeekrCoordinator, vin: str, key: str) -> None:
        super().__init__(coordinator)
        self._vin = vin
        self._attr_unique_id = f"{vin}_{key}"
        meta = (coordinator.data.get(vin) or {}).get("meta", {})
        self._attr_device_info = {
            "identifiers": {(DOMAIN, vin)},
            "name": f"Zeekr 7X {meta.get('nickname') or vin}",
            "manufacturer": "Zeekr",
            "model": meta.get("model") or "7X",
            "serial_number": vin,
        }

    @property
    def data(self) -> dict:
        return (self.coordinator.data or {}).get(self._vin) or {}

    async def send(self, command: str, service_id: str, params: list[dict],
                   optimistic: dict | None = None):
        return await self.coordinator.async_command(
            self._vin, command, service_id, params, optimistic=optimistic
        )
