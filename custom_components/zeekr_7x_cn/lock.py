"""Locks for Zeekr China (central door lock, charge-lid lock)."""
from __future__ import annotations

from homeassistant.components.lock import LockEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import ZeekrBaseEntity


def _sp(key, value):
    return [{"key": key, "value": value}]


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    ents = []
    for vin in (coordinator.data or {}):
        ents.append(ZeekrCentralLock(coordinator, vin))
        ents.append(ZeekrChargeLidLock(coordinator, vin))
    async_add_entities(ents)


class ZeekrCentralLock(ZeekrBaseEntity, LockEntity):
    _attr_translation_key = "doors"

    def __init__(self, coordinator, vin) -> None:
        super().__init__(coordinator, vin, "central_lock")

    @property
    def is_locked(self):
        return self.data.get("central_locked")

    async def async_lock(self, **kwargs) -> None:
        await self.send("start", "RDL", _sp("door", "all"), optimistic={"central_locked": True})

    async def async_unlock(self, **kwargs) -> None:
        await self.send("stop", "RDU", _sp("door", "all"), optimistic={"central_locked": False})


class ZeekrChargeLidLock(ZeekrBaseEntity, LockEntity):
    _attr_translation_key = "charge_lid"
    _attr_icon = "mdi:ev-plug-ccs2"

    def __init__(self, coordinator, vin) -> None:
        super().__init__(coordinator, vin, "charge_lid_lock")

    @property
    def is_locked(self):
        # no reliable status field; default to None (unknown)
        return None

    async def async_lock(self, **kwargs) -> None:
        await self.send("stop", "RDC", _sp("target", "front-charge-lid"))

    async def async_unlock(self, **kwargs) -> None:
        await self.send("start", "RDO", _sp("target", "front-charge-lid"))
