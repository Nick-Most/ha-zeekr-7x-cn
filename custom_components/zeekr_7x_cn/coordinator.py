"""DataUpdateCoordinator for Zeekr China — live cloud telemetry + remote control.

Full TSP chain (GW1->GW2->GW3) reversed and VERIFIED LIVE 2026-11-27, including remote
commands (climate / steering-wheel heat physically confirmed on the car). No phone, no
root, no logcat bridge.
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    AUTH_GRIC, CONF_AUTH_METHOD, CONF_GRIC_ACCESS_TOKEN, CONF_GRIC_REFRESH_TOKEN, DOMAIN,
    CONF_JWT, CONF_TSP_ACCESS_TOKEN, CONF_TSP_REFRESH_TOKEN, CONF_UTDID,
    CONF_VEHICLE_IDENTIFIER, UPDATE_INTERVAL_SECONDS,
)
from .gric import ZeekrGricClient, ZeekrGricError
from .schedule import SLOT_IDS, apply_change, slots
from .tsp import ZeekrTSPClient, ZeekrTSPError

_LOGGER = logging.getLogger(__name__)

# The limit is a separate request and almost never changes, so it is not worth
# one call per poll.
CHARGE_LIMIT_EVERY = 1800.0

# Command verdicts (queryProcessResult): the car answers within a minute,
# windows take longer to move so they get a shorter budget in the app.
COMMAND_POLL_EVERY = 2.0
COMMAND_TIMEOUT = 60.0
COMMAND_TIMEOUT_WINDOWS = 45.0
EVENT_COMMAND = f"{DOMAIN}_command"

# The schedule only changes when somebody changes it.
BOOKING_EVERY = 1800.0

# status enum helpers (values seen on the live car)
_OPEN = {"1"}          # door/trunk/hood open status: 1 = open
_WIN_OPEN = {"0", "1"}  # window winStatus: 2 = closed, else open
_UNLOCKED = {"0"}      # lock status: 1 = locked, 0 = unlocked


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _empty(v) -> bool:
    return v in ("", None)


def _zero(v) -> bool:
    """True for a connector/flag field that is absent or literally zero."""
    return _empty(v) or str(v) == "0"


# chargerState values that mean current is actually flowing into the battery.
# The cloud's own isCharging/isPluggedIn flags are hardcoded false on this car,
# so they cannot be used (verified 2026-12-01: charging at 5.3 kW, both false).
CHARGING_STATES = {"2", "15", "16", "24", "28"}
V2L_CONNECTOR = {"5", "7"}
GEARS = {"0": "p", "1": "r", "2": "n", "3": "d"}
USAGE_MODES = {"0": "asleep", "1": "awake", "2": "occupied", "13": "ready"}


def charging_state(ev: dict) -> str:
    """One readable state out of the three codes the app itself combines."""
    ac = str(ev.get("statusOfChargerConnection") or "0")
    dc = str(ev.get("dcDcConnectStatus") or "0")
    cs = str(ev.get("chargerState") or "")
    dis = str(ev.get("disChargeConnectStatus") or "0")
    if cs == "8" or dis == "7":
        return "v2l_active"
    if ac in V2L_CONNECTOR:
        return "v2l_connected"
    if _zero(ac) and _zero(dc):
        return "disconnected"
    if cs in CHARGING_STATES:
        return "charging"
    return {
        "3": "stopped_station", "25": "stopped_car", "4": "finished",
        "26": "finished", "6": "scheduled", "5": "battery_conditioning",
    }.get(cs) or ("scheduled" if str(ev.get("chargeSts") or "") in ("1", "2", "4")
                  else "waiting_station")


def parse_status(raw: dict) -> dict:
    """Flatten the GW3 status payload into the fields the entities use."""
    basic = (raw or {}).get("basicVehicleStatus") or {}
    add = (raw or {}).get("additionalVehicleStatus") or {}
    ev = add.get("electricVehicleStatus") or {}
    clim = add.get("climateStatus") or {}
    safe = add.get("drivingSafetyStatus") or {}
    maint = add.get("maintenanceStatus") or {}
    running = add.get("runningStatus") or {}
    behaviour = add.get("drivingBehaviourStatus") or {}
    tem = add.get("temStatus") or {}
    main12v = maint.get("mainBatteryStatus") or {}
    pos = basic.get("position") or {}

    ac_conn = ev.get("statusOfChargerConnection")
    dc_conn = ev.get("dcDcConnectStatus")
    plugged = (not _zero(ac_conn) and str(ac_conn) not in V2L_CONNECTOR) or not _zero(dc_conn)
    charge_u, charge_i = _num(ev.get("chargeUAct")), _num(ev.get("chargeIAct"))
    v2l_u, v2l_i = _num(ev.get("disChargeUAct")), _num(ev.get("disChargeIAct"))
    ttd = _num(ev.get("timeToTargetDisCharged"))
    charging_now = str(ev.get("chargerState") or "") in CHARGING_STATES
    tyre_warn = any(str(maint.get(f"tyre{kind}Warning{side}") or "0") != "0"
                    for kind in ("Pre", "Temp")
                    for side in ("Driver", "Passenger", "DriverRear", "PassengerRear"))

    def door_open(side):
        return safe.get(f"doorOpenStatus{side}") == "1"

    def door_unlocked(side):
        return safe.get(f"doorLockStatus{side}") == "0"

    def window_open(side):
        return clim.get(f"winStatus{side}") not in ("2", "", None)

    return {
        # energy
        "soc": _num(ev.get("chargeLevel")),
        "range_km": _num(ev.get("distanceToEmptyOnBatteryOnly")),
        # NOT ev["isCharging"]/["isPluggedIn"] — the cloud keeps both false always
        "is_charging": charging_now,
        "is_plugged_in": plugged,
        "charging_state": charging_state(ev),
        "charger_state": ev.get("chargerState"),
        "charge_status": ev.get("chargeSts"),
        # The cloud keeps reporting the last current/power after a charge stops
        # (seen live: chargerState 25 with chargeIAct still 23.8 A), so gate them
        # on actually charging. Voltage is left alone -- the grid is still there.
        "charge_voltage": charge_u,
        "charge_current": charge_i if charging_now else 0.0,
        "charge_power_kw": (round(charge_u * charge_i / 1000, 2)
                            if charging_now and charge_u and charge_i else 0.0),
        "charge_port_lid_open": str(ev.get("chargeLidDcAcStatus") or "0") == "1",
        "scheduled_charging": str(ev.get("chargeSts") or "") in ("1", "2", "4"),
        "cold_battery": ev.get("hvTempLevel"),
        "dc_pile_voltage": _num(ev.get("dcChargePileUAct")),
        "dc_pile_current": _num(ev.get("dcChargePileIAct")),
        "battery_preheating": str(ev.get("hvBatteryPreHeatingActive")).lower() == "true",
        "battery_soh": _num(main12v.get("stateOfHealth")) or None,
        "battery_12v": _num(main12v.get("voltage")),
        "range_20soc": _num(ev.get("distanceToEmptyOnBattery20Soc")),
        "range_100soc": _num(ev.get("distanceToEmptyOnBattery100Soc")),
        "v2l_delivering": (str(ev.get("chargerState") or "") == "8"
                           or str(ev.get("disChargeConnectStatus") or "0") == "7"),
        "v2l_voltage": v2l_u,
        "v2l_current": v2l_i,
        "v2l_power_w": (round(v2l_u * v2l_i, 1) if v2l_u and v2l_i else None),
        # 2046/2047 is the "unknown" sentinel
        "v2l_time_to_limit": None if ttd is None or ttd >= 2046 else ttd,
        "time_to_full_min": _num(ev.get("timeToFullyCharged")),
        "avg_consumption": _num(ev.get("averPowerConsumption")),
        # drivetrain
        "engine_status": basic.get("engineStatus"),
        "usage_mode": basic.get("usageMode"),
        "speed": _num(basic.get("speed")),
        "odometer": _num(maint.get("odometer")),
        "usage_mode": USAGE_MODES.get(str(basic.get("usageMode") or ""), basic.get("usageMode")),
        "gear": GEARS.get(str(behaviour.get("gearAutoStatus") or "")),
        "trip_a": _num(running.get("tripMeter1")),
        "trip_b": _num(running.get("tripMeter2")),
        "distance_to_service": _num(maint.get("distanceToService")),
        "days_to_service": _num(maint.get("daysToService")),
        "tyre_warning": tyre_warn,
        "parking_brake": str(safe.get("electricParkBrakeStatus") or "0") == "1",
        "trunk_unlocked": str(safe.get("trunkLockStatus") or "1") == "0",
        # v2.0-only fields (absent from v1.0; merged in by tsp.vehicle_status)
        "awake": (str(tem.get("powerMode")) != "1" if not _empty(tem.get("powerMode")) else None),
        "low_beam": (str(running.get("loBeam")) == "1"
                     if not _empty(running.get("loBeam")) else None),
        "high_beam": (str(running.get("hiBeam")) == "1"
                      if not _empty(running.get("hiBeam")) else None),
        "last_update": raw.get("updateTime"),
        # climate
        "ac_on": bool(clim.get("preClimateActive")),
        "cabin_temp": _num(clim.get("interiorTemp")),
        "exterior_temp": _num(clim.get("exteriorTemp")),
        "defrost_on": clim.get("defrost") not in ("0", "", None),
        "steering_wheel_heat_on": clim.get("steerWhlHeatingSts") == "1",
        # doors / locks / closures
        "central_locked": safe.get("centralLockingStatus") == "1",
        "door_open_fl": door_open("Driver"),
        "door_open_fr": door_open("Passenger"),
        "door_open_rl": door_open("DriverRear"),
        "door_open_rr": door_open("PassengerRear"),
        "door_unlocked_fl": door_unlocked("Driver"),
        "door_unlocked_fr": door_unlocked("Passenger"),
        "door_unlocked_rl": door_unlocked("DriverRear"),
        "door_unlocked_rr": door_unlocked("PassengerRear"),
        "trunk_open": safe.get("trunkOpenStatus") == "1",
        "frunk_open": safe.get("engineHoodOpenStatus") == "1",
        "window_open_fl": window_open("Driver"),
        "window_open_fr": window_open("Passenger"),
        "window_open_rl": window_open("DriverRear"),
        "window_open_rr": window_open("PassengerRear"),
        "sunroof_open": clim.get("sunroofOpenStatus") not in ("1", "", None),
        "window_pos_fl": _num(clim.get("winPosDriver")),
        "window_pos_fr": _num(clim.get("winPosPassenger")),
        "window_pos_rl": _num(clim.get("winPosDriverRear")),
        "window_pos_rr": _num(clim.get("winPosPassengerRear")),
        # tyres (pressure kPa, temp level)
        "tyre_p_fl": _num(maint.get("tyreStatusDriverRaw") or maint.get("tyreStatusDriver")),
        "tyre_p_fr": _num(maint.get("tyreStatusPassengerRaw") or maint.get("tyreStatusPassenger")),
        "tyre_p_rl": _num(maint.get("tyreStatusDriverRearRaw") or maint.get("tyreStatusDriverRear")),
        "tyre_p_rr": _num(maint.get("tyreStatusPassengerRearRaw") or maint.get("tyreStatusPassengerRear")),
        "tyre_t_fl": _num(maint.get("tyreTempDriver")),
        "tyre_t_fr": _num(maint.get("tyreTempPassenger")),
        "tyre_t_rl": _num(maint.get("tyreTempDriverRear")),
        "tyre_t_rr": _num(maint.get("tyreTempPassengerRear")),
        # location
        "latitude": _num(pos.get("latitude")),
        "longitude": _num(pos.get("longitude")),
        "raw": raw,
    }


class ZeekrCoordinator(DataUpdateCoordinator):
    """Logs into TSP, polls each vehicle's live status, and sends remote commands."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass, _LOGGER, name="zeekr_7x_cn",
            update_interval=timedelta(seconds=UPDATE_INTERVAL_SECONDS),
        )
        self.entry = entry
        self.is_gric = entry.data.get(CONF_AUTH_METHOD) == AUTH_GRIC
        if self.is_gric:
            self.client = ZeekrGricClient(
                refresh_token=entry.data.get(CONF_GRIC_REFRESH_TOKEN, ""),
                vehicle_identifier=entry.data.get(CONF_VEHICLE_IDENTIFIER, ""),
                device_id=entry.data.get(CONF_UTDID),
                access_token=entry.data.get(CONF_GRIC_ACCESS_TOKEN, ""),
            )
        else:
            self.client = ZeekrTSPClient(
                jwt_token=entry.data.get(CONF_JWT, ""),
                device_id=entry.data.get(CONF_UTDID, ""),
                access_token=entry.data.get(CONF_TSP_ACCESS_TOKEN, ""),
                refresh_token=entry.data.get(CONF_TSP_REFRESH_TOKEN, ""),
            )
        self._logged_in = False
        self.vehicles: list[dict] = []
        self._charge_limits: dict[str, float] = {}
        self._discharge_limits: dict[str, float] = {}
        self._charge_limits_at = 0.0
        self._booking: dict[str, dict] = {}
        self._booking_at = 0.0

    # ----- polling -----
    def _ensure_login(self) -> None:
        if not self._logged_in:
            self.client.login()
            self.vehicles = self.client.vehicle_list()
            self._logged_in = True

    def _persist_tokens(self) -> None:
        """Both gateways rotate their refresh token on every refresh — save the new
        pair back to the entry, or the session is lost on the next restart."""
        t = self.client.tokens()
        d = self.entry.data
        if self.is_gric:
            new = {CONF_GRIC_REFRESH_TOKEN: t["gric_refresh_token"],
                   CONF_GRIC_ACCESS_TOKEN: t["gric_access_token"]}
        else:
            new = {CONF_TSP_REFRESH_TOKEN: t["tsp_refresh_token"],
                   CONF_TSP_ACCESS_TOKEN: t["tsp_access_token"]}
        if any(d.get(k) != v for k, v in new.items()):
            self.hass.config_entries.async_update_entry(self.entry, data={**d, **new})

    def _poll(self) -> dict:
        self._ensure_login()
        now = time.monotonic()
        refresh_limits = now - self._charge_limits_at > CHARGE_LIMIT_EVERY
        if refresh_limits:
            self._charge_limits_at = now
        refresh_booking = now - self._booking_at > BOOKING_EVERY
        if refresh_booking:
            self._booking_at = now
        if not self.is_gric:
            # cheap: decodes the JWT exp, only hits the network with <1 day left
            self.client.ensure_fresh()
        out: dict[str, dict] = {}
        for v in self.vehicles:
            vin = v.get("vin") or v.get("vinCode")
            if not vin:
                continue
            try:
                status = parse_status(self.client.vehicle_status(vin))
            except (ZeekrTSPError, ZeekrGricError) as err:
                _LOGGER.warning("status %s refused: %s", vin, err)
                status = {"error": str(err)}
            if refresh_limits and hasattr(self.client, "charge_limit"):
                try:
                    limit = self.client.charge_limit(vin)
                except (ZeekrTSPError, ZeekrGricError) as err:
                    _LOGGER.debug("charge limit for %s unavailable: %s", vin, err)
                else:
                    if limit:
                        self._charge_limits[vin] = limit
                try:
                    dlimit = self.client.discharge_limit(vin)
                except (ZeekrTSPError, ZeekrGricError, AttributeError) as err:
                    _LOGGER.debug("discharge limit for %s unavailable: %s", vin, err)
                else:
                    if dlimit:
                        self._discharge_limits[vin] = dlimit
            if refresh_booking and hasattr(self.client, "booking"):
                try:
                    self._booking[vin] = self.client.booking(vin)
                except (ZeekrTSPError, ZeekrGricError) as err:
                    _LOGGER.debug("charge schedule for %s unavailable: %s", vin, err)
            self._attach_schedule(status, vin)
            status["charge_limit"] = self._charge_limits.get(vin)
            status["v2l_discharge_limit"] = self._discharge_limits.get(vin)
            # live charge figures the status document does not carry
            if status.get("is_plugged_in") and hasattr(self.client, "qrvs"):
                try:
                    live = self.client.qrvs(vin)
                except (ZeekrTSPError, ZeekrGricError) as err:
                    _LOGGER.debug("qrvs for %s unavailable: %s", vin, err)
                else:
                    speed = _num(live.get("chargeSpeed"))
                    power = _num(live.get("chargePower"))
                    status["charge_speed_kmh"] = speed if status.get("is_charging") else 0.0
                    if power is not None and status.get("is_charging"):
                        status["charge_power_kw"] = power
            # the countdown targets the limit, so the ETA is "charged to limit"
            minutes = status.get("time_to_full_min")
            status["charge_complete_time"] = (
                dt_util.utcnow() + timedelta(minutes=minutes)
                if status.get("is_charging") and minutes else None
            )
            plate = v.get("plateNo") or v.get("licensePlate")
            status["meta"] = {
                "vin": vin, "plate": plate,
                "model": v.get("appModelCode") or v.get("seriesName") or v.get("vehicleModel"),
                "is_owner": v.get("isOwner"),
                "nickname": v.get("nickName") or plate or vin,
            }
            out[vin] = status
        return out

    async def _async_update_data(self) -> dict:
        try:
            data = await self.hass.async_add_executor_job(self._poll)
        except (ZeekrTSPError, ZeekrGricError) as err:
            self._logged_in = False
            raise UpdateFailed(f"Zeekr auth error: {err}") from err
        except Exception as err:  # noqa: BLE001
            self._logged_in = False
            raise UpdateFailed(f"Zeekr transport error: {err}") from err
        finally:
            # a refresh may have rotated the pair before the failure: the old
            # refresh token is already dead, so save the new one either way
            self._persist_tokens()
        return data

    # ----- commands -----
    def _command(self, vin, command, service_id, params):
        self._ensure_login()
        return self.client.remote_control(vin, command, service_id, params)

    async def async_command(self, vin: str, command: str, service_id: str,
                            params: list[dict], optimistic: dict | None = None) -> dict:
        """Send a remote command (serviceId + serviceParameters) and refresh soon after."""
        try:
            res = await self.hass.async_add_executor_job(
                self._command, vin, command, service_id, params
            )
        finally:
            self._persist_tokens()
        code = str((res or {}).get("code"))
        if code not in ("000000", "1000", "0"):
            raise ZeekrTSPError(code, (res or {}).get("msg") or "command rejected")
        session_id = ((res or {}).get("data") or {}).get("sessionId")
        if session_id and hasattr(self.client, "command_result"):
            self.hass.async_create_task(
                self._await_verdict(vin, str(session_id), service_id, command))
        if optimistic and self.data and vin in self.data:
            self.data[vin].update(optimistic)
            self.async_update_listeners()
        # the car reflects the change after a few seconds; refresh then
        self.hass.async_create_task(self._delayed_refresh())
        return res

    def _attach_schedule(self, status: dict, vin: str) -> None:
        """Flatten the car's schedule into per-slot fields, in local time."""
        parsed = slots(self._booking.get(vin), dt_util.DEFAULT_TIME_ZONE)
        for slot_id in SLOT_IDS:
            slot = parsed.get(slot_id) or {}
            status[f"schedule_{slot_id}_enabled"] = slot.get("enabled")
            status[f"schedule_{slot_id}_start"] = slot.get("start")
            status[f"schedule_{slot_id}_end"] = slot.get("end")
            status[f"schedule_{slot_id}_start_car"] = slot.get("start_car")
            status[f"schedule_{slot_id}_end_car"] = slot.get("end_car")

    async def async_set_schedule(self, vin: str, slot_id: int, **change) -> None:
        """Write one slot. ZAZ rewrites everything, so send the whole schedule."""
        setting = apply_change(self._booking.get(vin), dt_util.DEFAULT_TIME_ZONE,
                               slot_id, **change)
        if not setting["settings"]:
            raise ZeekrTSPError("no_schedule", "the car schedule has not been read yet")
        res = await self.hass.async_add_executor_job(self.client.set_booking, vin, setting)
        code = str((res or {}).get("code"))
        if code not in ("000000", "1000", "0"):
            raise ZeekrTSPError(code, (res or {}).get("msg") or "schedule rejected")
        # re-read so the entities show what the car actually kept
        try:
            self._booking[vin] = await self.hass.async_add_executor_job(
                self.client.booking, vin)
        except (ZeekrTSPError, ZeekrGricError) as err:
            _LOGGER.debug("schedule re-read failed: %s", err)
        if self.data and vin in self.data:
            self._attach_schedule(self.data[vin], vin)
            self.async_update_listeners()

    async def _await_verdict(self, vin: str, session_id: str, service_id: str,
                             command: str) -> None:
        """Poll queryProcessResult so a refused command is not silently a success."""
        limit = COMMAND_TIMEOUT_WINDOWS if service_id == "RWS" else COMMAND_TIMEOUT
        deadline = time.monotonic() + limit
        verdict: str | None = None
        while verdict is None and time.monotonic() < deadline:
            await asyncio.sleep(COMMAND_POLL_EVERY)
            try:
                verdict = await self.hass.async_add_executor_job(
                    self.client.command_result, vin, session_id)
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("verdict poll failed: %s", err)
        verdict = verdict or "no_answer"
        message = f"{service_id} {command}: {verdict}"
        if verdict == "done":
            _LOGGER.debug("Zeekr command %s", message)
        else:
            _LOGGER.warning("Zeekr command %s", message)
        self.hass.bus.async_fire(EVENT_COMMAND, {
            "vin": vin, "service": service_id, "command": command, "result": verdict})

    async def _delayed_refresh(self) -> None:
        await asyncio.sleep(8)
        await self.async_request_refresh()

    # convenience for climate entity
    async def async_set_climate(self, vin: str, *, enabled: bool,
                                temperature: float | None = None, duration: int = 15) -> dict:
        params = [{"key": "AC", "value": "true" if enabled else "false"}]
        if enabled:
            params.append({"key": "AC.temp", "value": str(temperature if temperature is not None else 22.0)})
            params.append({"key": "AC.duration", "value": str(duration)})
        opt = {"ac_on": enabled}
        if enabled and temperature is not None:
            opt["ac_temp"] = float(temperature)
        return await self.async_command(vin, "start", "ZAF", params, optimistic=opt)
