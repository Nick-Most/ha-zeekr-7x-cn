"""The reads and command plumbing that are not part of the status document."""
from __future__ import annotations

import pytest

from conftest import Resp
from zeekr_7x_cn import tsp as T


def client(fake_session, script):
    return T.ZeekrTSPClient("jwt", "dev", session=fake_session(script),
                            access_token="a", refresh_token="r")


class TestQrvs:
    def test_returns_the_live_charging_figures(self, fake_session):
        c = client(fake_session, [lambda call: Resp({"code": "000000", "data": {
            "chargePower": "5.3", "chargeSpeed": "29", "chargeVoltage": "223.5"}})])
        assert c.qrvs("VIN")["chargeSpeed"] == "29"
        assert c.s.calls[0]["path"] == T.PATH_QRVS

    def test_missing_data_is_an_empty_dict(self, fake_session):
        c = client(fake_session, [lambda call: Resp({"code": "00A01", "msg": "no"})])
        assert c.qrvs("VIN") == {}


class TestDischargeLimit:
    def test_percent_times_ten(self, fake_session):
        c = client(fake_session, [lambda call: Resp({"code": "000000", "data": {"soc": "200"}})])
        assert c.discharge_limit("VIN") == 20.0

    @pytest.mark.parametrize("payload", [
        {"code": "000000", "data": {"soc": "0"}},
        {"code": "000000", "data": {}},
        {"code": "00A01", "msg": "nope"},
    ])
    def test_unset_or_refused_is_none(self, fake_session, payload):
        assert client(fake_session, [lambda call: Resp(payload)]).discharge_limit("VIN") is None


class TestBooking:
    def test_read_returns_the_schedule(self, fake_session):
        rows = [{"id": 1, "sts": 0, "startTime": "05:15:00", "endTime": "12:45:00"},
                {"id": 2, "sts": 0, "startTime": "22:00:00", "endTime": "06:00:00"}]
        c = client(fake_session, [lambda call: Resp({"code": "000000", "data": {
            "priorityToSoc": False, "settings": rows}})])
        out = c.booking("VIN")
        assert out["settings"] == rows
        assert c.s.calls[0]["path"] == T.PATH_BOOKING_GET

    def test_write_wraps_the_whole_setting(self, fake_session):
        setting = {"priorityToSoc": False,
                   "settings": [{"id": 1, "sts": 1, "startTime": "23:00:00",
                                 "endTime": "06:00:00"}]}
        c = client(fake_session, [lambda call: Resp({"code": "000000", "data": {}})])
        c.set_booking("VIN", setting)
        call = c.s.calls[0]
        assert call["path"] == T.PATH_BOOKING_SET
        assert call["body"] == {"serviceId": "ZAZ", "bookingDetailSetting": setting}


class TestCommandResult:
    @pytest.mark.parametrize("status,expected", [
        ("1", T.RESULT_DONE),
        ("2", T.RESULT_REJECTED),
        ("0", None),          # still running
        ("", None),
    ])
    def test_verdict_codes(self, fake_session, status, expected):
        c = client(fake_session, [lambda call: Resp(
            {"code": "000000", "data": {"status": status}})])
        assert c.command_result("VIN", "sid-1") == expected

    def test_passes_the_session_id(self, fake_session):
        c = client(fake_session, [lambda call: Resp({"code": "000000", "data": {"status": "1"}})])
        c.command_result("VIN", "sid-42")
        assert c.s.calls[0]["params"] == {"sessionId": "sid-42"}
        assert c.s.calls[0]["path"] == T.PATH_CONTROL_RESULT

    def test_non_dict_data_is_pending_not_a_crash(self, fake_session):
        c = client(fake_session, [lambda call: Resp({"code": "000000", "data": None})])
        assert c.command_result("VIN", "s") is None


class TestRemoteControlBody:
    def test_body_shape_is_unchanged(self, fake_session):
        c = client(fake_session, [lambda call: Resp({"code": "000000", "data": {}})])
        c.remote_control("VIN", "start", "RHL", [{"key": "rhl", "value": "light-flash"}])
        call = c.s.calls[0]
        assert call["path"] == T.PATH_CONTROL
        assert call["body"] == {"serviceId": "RHL", "command": "start",
                                "setting": {"serviceParameters": [
                                    {"key": "rhl", "value": "light-flash"}]}}

    def test_none_parameters_omit_the_setting_block(self, fake_session):
        """ZAN is sent with no `setting` at all."""
        c = client(fake_session, [lambda call: Resp({"code": "000000", "data": {}})])
        c.remote_control("VIN", "start", "ZAN", None)
        assert c.s.calls[0]["body"] == {"serviceId": "ZAN", "command": "start"}
