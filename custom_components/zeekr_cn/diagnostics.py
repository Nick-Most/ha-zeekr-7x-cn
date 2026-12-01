"""Diagnostics for Zeekr China.

Dumps the raw status document the TSP gateway returned, which is the only
practical way to see which fields a given car/firmware actually reports.
Credentials and anything that identifies the car or its owner are redacted;
the keys stay visible, so the payload shape is still readable.
"""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN

# credentials + anything identifying the car or owner
TO_REDACT = {
    "jwt_token", "tsp_access_token", "tsp_refresh_token",
    "gric_access_token", "gric_refresh_token", "vehicle_identifier",
    "mobile", "utdid", "device_id",
    "vin", "vinCode", "plateNo", "plate", "licensePlate", "nickName", "nickname",
    "latitude", "longitude", "lat", "lon", "lng",
    "userId", "user_id", "clientId", "client_id",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    data = coordinator.data or {}
    return {
        "entry_data": async_redact_data(dict(entry.data), TO_REDACT),
        "vehicles": async_redact_data(list(coordinator.vehicles or []), TO_REDACT),
        "vehicle_count": len(data),
        # parsed view per car, plus the untouched gateway document under "raw"
        "status": [async_redact_data(v, TO_REDACT) for v in data.values()],
    }
