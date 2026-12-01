"""Charge schedule: the car keeps it on Beijing time, Home Assistant shows local.

The car applies `startTime`/`endTime` against its own clock, which is fixed at
UTC+8 regardless of where the car is. Home Assistant shows and accepts the time
in the user's zone, so every value crosses that boundary on the way in and out.

Kyiv is UTC+2 in winter and UTC+3 in summer, so the offset to the car is +6 or
+7 hours and changes twice a year. A window stored as 05:00 in the car means
23:00 Kyiv in winter and 00:00 Kyiv in summer: the stored value does not move,
its local meaning does. These functions always convert with the offset in force
on the given day, so the entities tell the truth at the moment they are read --
but a schedule set before a DST change will shift by an hour in local terms
until it is set again.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone, tzinfo

# The car's clock. Not a named zone on purpose: Beijing has had no DST since 1991
# and the car does not follow the local zone of wherever it is parked.
CAR_TZ = timezone(timedelta(hours=8))

SLOT_IDS = (1, 2)


def _convert(value: time, src: tzinfo, dst: tzinfo, on_date: date | None = None) -> time:
    day = on_date or datetime.now(src).date()
    return datetime.combine(day, value, tzinfo=src).astimezone(dst).time()


def car_to_local(value: time, local_tz: tzinfo, on_date: date | None = None) -> time:
    """A time as the car stores it -> the same instant in the local zone."""
    return _convert(value, CAR_TZ, local_tz, on_date)


def local_to_car(value: time, local_tz: tzinfo, on_date: date | None = None) -> time:
    """A time the user picked locally -> what the car must store."""
    return _convert(value, local_tz, CAR_TZ, on_date)


def parse_car_time(value: str | None) -> time | None:
    """`"05:15:00"` -> time(5, 15). Returns None for anything unusable."""
    if not value:
        return None
    parts = str(value).split(":")
    try:
        nums = [int(p) for p in parts[:3]]
    except ValueError:
        return None
    while len(nums) < 3:
        nums.append(0)
    if not (0 <= nums[0] < 24 and 0 <= nums[1] < 60 and 0 <= nums[2] < 60):
        return None
    return time(*nums)


def format_car_time(value: time) -> str:
    return value.strftime("%H:%M:%S")


def slots(booking: dict | None, local_tz: tzinfo) -> dict[int, dict]:
    """Car schedule -> {slot id: {enabled, start, end}} with local times."""
    out: dict[int, dict] = {}
    for row in ((booking or {}).get("settings") or []):
        if not isinstance(row, dict) or row.get("id") is None:
            continue
        try:
            slot_id = int(row["id"])
        except (TypeError, ValueError):
            continue
        start = parse_car_time(row.get("startTime"))
        end = parse_car_time(row.get("endTime"))
        out[slot_id] = {
            "enabled": str(row.get("sts") or "0") == "1",
            "start": car_to_local(start, local_tz) if start else None,
            "end": car_to_local(end, local_tz) if end else None,
            "start_car": start,
            "end_car": end,
        }
    return out


def apply_change(booking: dict | None, local_tz: tzinfo, slot_id: int, *,
                 enabled: bool | None = None, start: time | None = None,
                 end: time | None = None) -> dict:
    """Build the COMPLETE setting ZAZ expects: last read + this one change.

    ZAZ rewrites the whole schedule, so a partial body would wipe the other slot.
    """
    booking = booking or {}
    settings = []
    for row in (booking.get("settings") or []):
        if not isinstance(row, dict) or row.get("id") is None:
            continue
        item = {
            "id": int(row["id"]),
            "sts": int(row.get("sts") or 0),
            "startTime": str(row.get("startTime") or "00:00:00"),
            "endTime": str(row.get("endTime") or "00:00:00"),
        }
        if item["id"] == slot_id:
            if enabled is not None:
                item["sts"] = 1 if enabled else 0
            if start is not None:
                item["startTime"] = format_car_time(local_to_car(start, local_tz))
            if end is not None:
                item["endTime"] = format_car_time(local_to_car(end, local_tz))
        settings.append(item)
    return {"priorityToSoc": bool(booking.get("priorityToSoc")), "settings": settings}
