"""Command verdicts, live charge figures, and the limit numbers."""
from __future__ import annotations

import asyncio

import pytest

import zeekr_cn.coordinator as mod
from zeekr_cn.coordinator import EVENT_COMMAND


@pytest.fixture
def fast_polls(monkeypatch):
    monkeypatch.setattr(mod, "COMMAND_POLL_EVERY", 0.0)
    monkeypatch.setattr(mod, "COMMAND_TIMEOUT", 0.3)
    monkeypatch.setattr(mod, "COMMAND_TIMEOUT_WINDOWS", 0.3)


def coord(build):
    hass, entry, c = build({"jwt_token": "j", "utdid": "u"})
    c._logged_in = True
    c.vehicles = [{"vin": "V1"}]
    return hass, c


class TestVerdict:
    def test_done_is_reported(self, build, fast_polls):
        hass, c = coord(build)
        c.client.command_result = lambda vin, sid: "done"
        asyncio.run(c._await_verdict("V1", "sid1", "RDU", "start"))
        assert hass.bus.events == [(EVENT_COMMAND, {
            "vin": "V1", "service": "RDU", "command": "start", "result": "done"})]

    def test_rejected_is_reported(self, build, fast_polls):
        hass, c = coord(build)
        c.client.command_result = lambda vin, sid: "rejected"
        asyncio.run(c._await_verdict("V1", "s", "RCS", "stop"))
        assert hass.bus.events[0][1]["result"] == "rejected"

    def test_silence_becomes_no_answer(self, build, fast_polls):
        hass, c = coord(build)
        c.client.command_result = lambda vin, sid: None
        asyncio.run(c._await_verdict("V1", "s", "ZAF", ""))
        assert hass.bus.events[0][1]["result"] == "no_answer"

    def test_poll_errors_do_not_abort_the_wait(self, build, fast_polls):
        hass, c = coord(build)
        calls = []

        def flaky(vin, sid):
            calls.append(sid)
            if len(calls) < 3:
                raise mod.ZeekrTSPError("500", "boom")
            return "done"

        c.client.command_result = flaky
        asyncio.run(c._await_verdict("V1", "s", "RDU", "start"))
        assert hass.bus.events[0][1]["result"] == "done"
        assert len(calls) >= 3

    def test_session_id_starts_a_wait(self, build, fast_polls):
        hass, c = coord(build)
        c.client.remote_control = lambda *a: {"code": "000000", "data": {"sessionId": "abc"}}
        c.client.command_result = lambda vin, sid: "done"
        asyncio.run(c.async_command("V1", "start", "RHL", []))
        assert hass.tasks, "no verdict task was created"
        asyncio.run(hass.tasks[0])
        assert hass.bus.events[0][1] == {
            "vin": "V1", "service": "RHL", "command": "start", "result": "done"}

    def test_no_session_id_means_no_wait(self, build, fast_polls):
        hass, c = coord(build)
        c.client.remote_control = lambda *a: {"code": "000000", "data": {}}
        asyncio.run(c.async_command("V1", "start", "RHL", []))
        assert not hass.bus.events


class TestLiveFigures:
    def _poll(self, build, status, qrvs=None, monkeypatch=None):
        hass, c = coord(build)
        c.client.vehicle_status = lambda vin: {}
        c.client.charge_limit = lambda vin: 80.0
        c.client.discharge_limit = lambda vin: 20.0
        c.client.qrvs = lambda vin: dict(qrvs or {})
        monkeypatch.setattr(mod, "parse_status", lambda raw: dict(status))
        return c._poll()["V1"]

    def test_qrvs_overrides_computed_power_while_charging(self, build, monkeypatch):
        out = self._poll(build, {"is_plugged_in": True, "is_charging": True,
                                 "charge_power_kw": 5.34},
                         {"chargePower": "5.3", "chargeSpeed": "29"}, monkeypatch)
        assert out["charge_power_kw"] == 5.3
        assert out["charge_speed_kmh"] == 29.0

    def test_speed_is_zero_when_plugged_but_idle(self, build, monkeypatch):
        out = self._poll(build, {"is_plugged_in": True, "is_charging": False,
                                 "charge_power_kw": 0.0},
                         {"chargePower": "5.3", "chargeSpeed": "29"}, monkeypatch)
        assert out["charge_speed_kmh"] == 0.0
        assert out["charge_power_kw"] == 0.0

    def test_qrvs_is_skipped_when_unplugged(self, build, monkeypatch):
        hass, c = coord(build)
        c.client.vehicle_status = lambda vin: {}
        c.client.charge_limit = lambda vin: 80.0
        c.client.discharge_limit = lambda vin: 20.0
        hits = []
        c.client.qrvs = lambda vin: hits.append(vin) or {}
        monkeypatch.setattr(mod, "parse_status", lambda raw: {"is_plugged_in": False})
        c._poll()
        assert hits == []

    def test_both_limits_are_attached(self, build, monkeypatch):
        out = self._poll(build, {"is_plugged_in": False}, None, monkeypatch)
        assert out["charge_limit"] == 80.0
        assert out["v2l_discharge_limit"] == 20.0
