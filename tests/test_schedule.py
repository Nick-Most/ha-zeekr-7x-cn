"""Charge schedule: Beijing clock in the car, local clock in Home Assistant."""
from __future__ import annotations

from datetime import date, time
from zoneinfo import ZoneInfo

import pytest

from zeekr_7x_cn import schedule as S

KYIV = ZoneInfo("Europe/Kyiv")
WINTER = date(2026, 1, 15)      # Kyiv is UTC+2 -> car is +6 ahead
SUMMER = date(2026, 7, 15)      # Kyiv is UTC+3 -> car is +5 ahead


class TestConversion:
    def test_the_documented_winter_example(self):
        """23:00 in Kyiv in winter is 05:00 on the car's clock."""
        assert S.local_to_car(time(23, 0), KYIV, WINTER) == time(5, 0)
        assert S.car_to_local(time(5, 0), KYIV, WINTER) == time(23, 0)

    def test_summer_shifts_by_one_hour(self):
        assert S.local_to_car(time(23, 0), KYIV, SUMMER) == time(4, 0)
        assert S.car_to_local(time(5, 0), KYIV, SUMMER) == time(0, 0)

    def test_a_stored_window_means_a_different_local_time_after_dst(self):
        """The car keeps 05:00; what that means locally moves by an hour."""
        assert S.car_to_local(time(5, 0), KYIV, WINTER) != S.car_to_local(time(5, 0), KYIV, SUMMER)

    @pytest.mark.parametrize("value", [time(0, 0), time(6, 30), time(12, 45),
                                       time(22, 0), time(23, 59)])
    @pytest.mark.parametrize("day", [WINTER, SUMMER])
    def test_round_trip_is_lossless(self, value, day):
        assert S.car_to_local(S.local_to_car(value, KYIV, day), KYIV, day) == value

    def test_midnight_wrap_keeps_only_the_clock(self):
        # 22:00 Kyiv winter -> 04:00 next day on the car; only the time matters
        assert S.local_to_car(time(22, 0), KYIV, WINTER) == time(4, 0)


class TestParsing:
    @pytest.mark.parametrize("raw,expected", [
        ("05:15:00", time(5, 15)), ("22:00:00", time(22, 0)),
        ("6:5:3", time(6, 5, 3)), ("07:30", time(7, 30)),
    ])
    def test_parses_the_cloud_format(self, raw, expected):
        assert S.parse_car_time(raw) == expected

    @pytest.mark.parametrize("raw", [None, "", "nonsense", "25:00:00", "10:70:00"])
    def test_rejects_junk(self, raw):
        assert S.parse_car_time(raw) is None

    def test_formats_back_with_seconds(self):
        assert S.format_car_time(time(5, 15)) == "05:15:00"


# the real schedule this car returned
BOOKING = {"priorityToSoc": False, "settings": [
    {"id": 1, "sts": 0, "startTime": "05:15:00", "endTime": "12:45:00"},
    {"id": 2, "sts": 0, "startTime": "22:00:00", "endTime": "06:00:00"},
]}


class TestSlots:
    def test_reads_both_windows_in_local_time(self):
        out = S.slots(BOOKING, KYIV)
        assert set(out) == {1, 2}
        assert out[1]["enabled"] is False
        # 05:15 on the car is 23:15 the evening before, in Kyiv winter
        assert out[1]["start_car"] == time(5, 15)
        assert out[1]["start"] == S.car_to_local(time(5, 15), KYIV)

    def test_enabled_flag(self):
        b = {"settings": [{"id": 1, "sts": 1, "startTime": "01:00:00", "endTime": "02:00:00"}]}
        assert S.slots(b, KYIV)[1]["enabled"] is True

    @pytest.mark.parametrize("booking", [None, {}, {"settings": []},
                                         {"settings": [{"no_id": 1}, "junk"]}])
    def test_unusable_input_is_empty_not_an_error(self, booking):
        assert S.slots(booking, KYIV) == {}


class TestApplyChange:
    def test_the_other_slot_is_preserved(self):
        """ZAZ rewrites everything, so a partial body would wipe slot 2."""
        out = S.apply_change(BOOKING, KYIV, 1, enabled=True)
        assert len(out["settings"]) == 2
        two = next(r for r in out["settings"] if r["id"] == 2)
        assert two == {"id": 2, "sts": 0, "startTime": "22:00:00", "endTime": "06:00:00"}

    def test_enabling_sets_sts(self):
        out = S.apply_change(BOOKING, KYIV, 2, enabled=True)
        assert next(r for r in out["settings"] if r["id"] == 2)["sts"] == 1

    def test_a_local_start_is_written_on_the_car_clock(self, monkeypatch):
        out = S.apply_change(BOOKING, KYIV, 1, start=time(23, 0))
        written = next(r for r in out["settings"] if r["id"] == 1)["startTime"]
        # depends on the offset in force today, so compare against the converter
        assert written == S.format_car_time(S.local_to_car(time(23, 0), KYIV))
        assert written.endswith(":00")

    def test_untouched_fields_keep_their_value(self):
        out = S.apply_change(BOOKING, KYIV, 1, enabled=True)
        one = next(r for r in out["settings"] if r["id"] == 1)
        assert one["startTime"] == "05:15:00" and one["endTime"] == "12:45:00"

    def test_priority_flag_is_carried_through(self):
        out = S.apply_change({**BOOKING, "priorityToSoc": True}, KYIV, 1, enabled=True)
        assert out["priorityToSoc"] is True

    def test_empty_booking_yields_no_settings(self):
        assert S.apply_change(None, KYIV, 1, enabled=True)["settings"] == []


# --------------------------------------------------------------------------
# the coordinator side
# --------------------------------------------------------------------------
class TestCoordinatorSchedule:
    def _coord(self, build):
        hass, entry, c = build({"jwt_token": "j", "utdid": "u"})
        c._logged_in = True
        c.vehicles = [{"vin": "V1"}]
        c._booking["V1"] = {k: v for k, v in BOOKING.items()}
        c.data = {"V1": {}}
        return hass, c

    def test_turning_a_window_on_sends_the_whole_schedule(self, build):
        import asyncio
        hass, c = self._coord(build)
        sent = []
        c.client.set_booking = lambda vin, setting: sent.append(setting) or {"code": "000000"}
        c.client.booking = lambda vin: BOOKING
        asyncio.run(c.async_set_schedule("V1", 1, enabled=True))
        assert len(sent) == 1
        assert [r["id"] for r in sent[0]["settings"]] == [1, 2]
        assert next(r for r in sent[0]["settings"] if r["id"] == 1)["sts"] == 1

    def test_a_rejected_write_raises(self, build):
        import asyncio
        from zeekr_7x_cn.coordinator import ZeekrTSPError
        hass, c = self._coord(build)
        c.client.set_booking = lambda vin, setting: {"code": "046111", "msg": "nope"}
        c.client.booking = lambda vin: BOOKING
        with pytest.raises(ZeekrTSPError):
            asyncio.run(c.async_set_schedule("V1", 1, enabled=True))

    def test_writing_without_a_read_is_refused(self, build):
        import asyncio
        from zeekr_7x_cn.coordinator import ZeekrTSPError
        hass, entry, c = build({"jwt_token": "j", "utdid": "u"})
        c._booking.clear()
        with pytest.raises(ZeekrTSPError):
            asyncio.run(c.async_set_schedule("V1", 1, enabled=True))

    def test_the_schedule_is_re_read_after_a_write(self, build):
        import asyncio
        hass, c = self._coord(build)
        c.client.set_booking = lambda vin, setting: {"code": "000000"}
        reads = []
        after = {"priorityToSoc": False, "settings": [
            {"id": 1, "sts": 1, "startTime": "05:15:00", "endTime": "12:45:00"},
            {"id": 2, "sts": 0, "startTime": "22:00:00", "endTime": "06:00:00"}]}
        c.client.booking = lambda vin: reads.append(vin) or after
        asyncio.run(c.async_set_schedule("V1", 1, enabled=True))
        assert reads == ["V1"]
        assert c.data["V1"]["schedule_1_enabled"] is True

    def test_poll_attaches_local_times(self, build, monkeypatch):
        import zeekr_7x_cn.coordinator as mod
        hass, c = self._coord(build)
        from conftest import stub_reads
        stub_reads(c, booking=lambda vin: BOOKING)
        monkeypatch.setattr(mod, "parse_status", lambda raw: {})
        out = c._poll()["V1"]
        assert out["schedule_1_start_car"] == time(5, 15)
        assert out["schedule_1_start"] == S.car_to_local(time(5, 15), KYIV)
        assert out["schedule_2_enabled"] is False
