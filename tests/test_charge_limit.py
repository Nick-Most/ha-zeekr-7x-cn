"""Charge limit and the charge-completion estimate."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from conftest import Resp
from zeekr_cn import tsp as T


class TestChargeLimitRead:
    def _client(self, fake_session, script):
        return T.ZeekrTSPClient("jwt", "dev", session=fake_session(script),
                                access_token="a", refresh_token="r")

    def test_percent_times_ten_is_decoded(self, fake_session):
        """The live cloud answers {"soc": "800"} for an 80% limit."""
        c = self._client(fake_session, [lambda call: Resp(
            {"code": "000000", "data": {"soc": "800", "socTime": "2026-11-29 06:07:29"}})])
        assert c.charge_limit("VIN") == 80.0

    def test_uses_the_charge_manage_endpoint(self, fake_session):
        c = self._client(fake_session, [lambda call: Resp(
            {"code": "000000", "data": {"soc": "800"}})])
        c.charge_limit("VIN")
        assert c.s.calls[0]["path"] == "/ms-charge-manage/api/v1.0/charge/getLatestSoc"
        assert c.s.calls[0]["headers"].get("X-VIN")

    @pytest.mark.parametrize("payload", [
        {"code": "000000", "data": {"soc": "0"}},        # 0 = no limit stored
        {"code": "000000", "data": {}},                  # no field
        {"code": "000000", "data": {"soc": "abc"}},      # not a number
        {"code": "00A01", "msg": "404 Not Found"},       # endpoint refused
    ])
    def test_unusable_answers_give_none(self, fake_session, payload):
        c = self._client(fake_session, [lambda call: Resp(payload)])
        assert c.charge_limit("VIN") is None


class TestCompletionEstimate:
    """The ETA is computed in the coordinator, where "now" is known."""

    def _poll_once(self, build, status):
        hass, entry, c = build({"jwt_token": "j", "utdid": "u"})
        c._logged_in = True
        c.vehicles = [{"vin": "V1"}]
        c.client.vehicle_status = lambda vin: {}
        c.client.charge_limit = lambda vin: 80.0
        c.client.discharge_limit = lambda vin: None
        c.client.qrvs = lambda vin: {}
        import zeekr_cn.coordinator as mod
        c_parse = mod.parse_status
        mod.parse_status = lambda raw: dict(status)
        try:
            return c._poll()["V1"]
        finally:
            mod.parse_status = c_parse

    def test_eta_is_now_plus_remaining_minutes(self, build):
        out = self._poll_once(build, {"is_charging": True, "time_to_full_min": 167.0})
        expected = datetime.now(timezone.utc) + timedelta(minutes=167)
        assert abs((out["charge_complete_time"] - expected).total_seconds()) < 5

    def test_no_eta_when_not_charging(self, build):
        out = self._poll_once(build, {"is_charging": False, "time_to_full_min": 167.0})
        assert out["charge_complete_time"] is None

    def test_no_eta_without_a_countdown(self, build):
        out = self._poll_once(build, {"is_charging": True, "time_to_full_min": None})
        assert out["charge_complete_time"] is None

    def test_limit_is_attached_to_the_vehicle(self, build):
        out = self._poll_once(build, {"is_charging": True, "time_to_full_min": 60})
        assert out["charge_limit"] == 80.0


class TestLimitThrottle:
    def test_limit_is_not_read_on_every_poll(self, build):
        hass, entry, c = build({"jwt_token": "j", "utdid": "u"})
        c._logged_in = True
        c.vehicles = [{"vin": "V1"}]
        c.client.vehicle_status = lambda vin: {}
        c.client.discharge_limit = lambda vin: None
        c.client.qrvs = lambda vin: {}
        calls = []
        c.client.charge_limit = lambda vin: (calls.append(vin), 80.0)[1]
        c._poll()
        c._poll()
        c._poll()
        assert len(calls) == 1              # cached for CHARGE_LIMIT_EVERY

    def test_cached_limit_survives_a_failed_read(self, build):
        from zeekr_cn.coordinator import ZeekrTSPError
        hass, entry, c = build({"jwt_token": "j", "utdid": "u"})
        c._logged_in = True
        c.vehicles = [{"vin": "V1"}]
        c.client.vehicle_status = lambda vin: {}
        c.client.discharge_limit = lambda vin: None
        c.client.qrvs = lambda vin: {}
        c.client.charge_limit = lambda vin: 80.0
        assert c._poll()["V1"]["charge_limit"] == 80.0
        c._charge_limits_at = 0.0           # force a re-read
        def boom(vin):
            raise ZeekrTSPError("500", "nope")
        c.client.charge_limit = boom
        assert c._poll()["V1"]["charge_limit"] == 80.0
