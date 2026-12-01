"""Merging the v1.0 and v2.0 status documents, and parsing the result.

The fixtures are the real documents this car returned on 2026-12-01 while it was
charging at ~5.3 kW, with identifiers redacted.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from conftest import Resp
from zeekr_7x_cn import tsp as T
from zeekr_7x_cn.coordinator import charging_state, parse_status

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def v1():
    return json.loads((FIXTURES / "status_v1.json").read_text())


@pytest.fixture
def v2():
    return json.loads((FIXTURES / "status_v2.json").read_text())


# --------------------------------------------------------------------------
# normalising the two shapes
# --------------------------------------------------------------------------
class TestSections:
    def test_v1_is_nested_v2_is_flat(self, v1, v2):
        s1, s2 = T.status_sections(v1), T.status_sections(v2)
        assert "electricVehicleStatus" in s1 and "electricVehicleStatus" in s2
        assert s1["electricVehicleStatus"]["chargerState"] == "2"

    def test_v2_section_aliases_are_normalised(self, v2):
        s2 = T.status_sections(v2)
        # v2 calls them "basic" and "additionalMaintenanceStatus"
        assert "basicVehicleStatus" in s2
        assert "maintenanceStatus" in s2
        assert "basic" not in s2 and "additionalMaintenanceStatus" not in s2

    def test_non_dict_top_level_keys_are_ignored(self):
        assert T.status_sections({"updateTime": 123, "dkamModel": "x"}) == {}


class TestMerge:
    def test_primary_wins_over_secondary(self):
        merged = T.merge_sections({"s": {"a": "1"}}, {"s": {"a": "2"}})
        assert merged["s"]["a"] == "1"

    def test_secondary_fills_empty_and_missing(self):
        merged = T.merge_sections({"s": {"a": "", "b": None}}, {"s": {"a": "2", "b": "3", "c": "4"}})
        assert merged["s"] == {"a": "2", "b": "3", "c": "4"}

    def test_secondary_empties_never_overwrite(self):
        merged = T.merge_sections({"s": {"a": "1"}}, {"s": {"a": ""}})
        assert merged["s"]["a"] == "1"

    def test_new_sections_are_added(self):
        merged = T.merge_sections({"a": {"x": 1}}, {"b": {"y": 2}})
        assert merged["b"] == {"y": 2}

    def test_real_documents_union(self, v1, v2):
        merged = T.merge_sections(T.status_sections(v1), T.status_sections(v2))
        ev = merged["electricVehicleStatus"]
        # only v1 has these
        assert ev["distanceToEmptyOnBattery20Soc"] == "422"
        assert merged["climateStatus"]["winStatusDriver"] == "2"
        # only v2 has these
        assert merged["temStatus"]["powerMode"]
        assert "loBeam" in merged["runningStatus"]


# --------------------------------------------------------------------------
# the client call
# --------------------------------------------------------------------------
class TestVehicleStatus:
    def _client(self, fake_session, script):
        return T.ZeekrTSPClient("jwt", "dev", session=fake_session(script),
                                access_token="a", refresh_token="r")

    def test_fetches_both_versions_and_reassembles(self, fake_session, v1, v2):
        c = self._client(fake_session, [
            lambda call: Resp({"code": "000000", "data": v1}),
            lambda call: Resp({"code": "000000", "data": v2}),
        ])
        out = c.vehicle_status("VIN")
        assert set(out) == {"basicVehicleStatus", "additionalVehicleStatus", "updateTime"}
        add = out["additionalVehicleStatus"]
        assert add["electricVehicleStatus"]["chargerState"] == "2"
        assert "loBeam" in add["runningStatus"]          # came from v2
        assert add["climateStatus"]["winStatusDriver"]   # came from v1
        assert out["basicVehicleStatus"]["usageMode"]

    def test_requests_the_two_documented_paths(self, fake_session, v1, v2):
        c = self._client(fake_session, [
            lambda call: Resp({"code": "000000", "data": v1}),
            lambda call: Resp({"code": "000000", "data": v2}),
        ])
        c.vehicle_status("VIN")
        paths = [call["path"] for call in c.s.calls]
        assert paths == [T.PATH_STATUS_V1, T.PATH_STATUS_V2]
        assert c.s.calls[0]["params"]["latest"] == ""
        assert c.s.calls[1]["params"]["latest"] == "false"

    def test_v2_failure_still_yields_v1(self, fake_session, v1):
        c = self._client(fake_session, [
            lambda call: Resp({"code": "000000", "data": v1}),
            lambda call: Resp({"code": "00A01", "msg": "404 Not Found"}),
        ])
        out = c.vehicle_status("VIN")
        assert out["additionalVehicleStatus"]["electricVehicleStatus"]["chargerState"] == "2"

    def test_v1_failure_still_yields_v2(self, fake_session, v2):
        c = self._client(fake_session, [
            lambda call: Resp({"code": "00A01", "msg": "nope"}),
            lambda call: Resp({"code": "000000", "data": v2}),
        ])
        out = c.vehicle_status("VIN")
        assert out["additionalVehicleStatus"]["temStatus"]["powerMode"]

    def test_both_failing_reports_an_error_document(self, fake_session):
        c = self._client(fake_session, [
            lambda call: Resp({"code": "x", "msg": "a"}),
            lambda call: Resp({"code": "y", "msg": "b"}),
        ])
        out = c.vehicle_status("VIN")
        assert out["_code"] == "no_status"


# --------------------------------------------------------------------------
# the charging bug this change exists to fix
# --------------------------------------------------------------------------
class TestChargingDetection:
    def test_cloud_flags_are_false_while_actually_charging(self, v1):
        """The premise: isCharging/isPluggedIn cannot be trusted."""
        ev = v1["additionalVehicleStatus"]["electricVehicleStatus"]
        assert ev["isCharging"] is False
        assert ev["isPluggedIn"] is False
        assert ev["chargerState"] == "2"          # ...but it IS charging
        assert float(ev["chargeIAct"]) > 0

    def test_parse_reports_charging_from_the_real_payload(self, v1):
        d = parse_status(v1)
        assert d["is_charging"] is True
        assert d["is_plugged_in"] is True
        assert d["charging_state"] == "charging"
        assert d["charge_power_kw"] == pytest.approx(5.34, abs=0.01)

    @pytest.mark.parametrize("state", sorted(T_STATES := {"2", "15", "16", "24", "28"}))
    def test_every_charging_code_counts(self, state):
        assert parse_status({"additionalVehicleStatus": {
            "electricVehicleStatus": {"chargerState": state,
                                      "statusOfChargerConnection": "3"}}})["is_charging"]

    def test_idle_is_not_charging(self):
        d = parse_status({"additionalVehicleStatus": {"electricVehicleStatus": {
            "chargerState": "0", "statusOfChargerConnection": "0", "dcDcConnectStatus": "0"}}})
        assert d["is_charging"] is False
        assert d["is_plugged_in"] is False
        assert d["charging_state"] == "disconnected"

    @pytest.mark.parametrize("ev,expected", [
        ({"statusOfChargerConnection": "0", "dcDcConnectStatus": "0"}, "disconnected"),
        ({"statusOfChargerConnection": "3", "chargerState": "2"}, "charging"),
        ({"statusOfChargerConnection": "3", "chargerState": "3"}, "stopped_station"),
        ({"statusOfChargerConnection": "3", "chargerState": "25"}, "stopped_car"),
        ({"statusOfChargerConnection": "3", "chargerState": "4"}, "finished"),
        ({"statusOfChargerConnection": "3", "chargerState": "6"}, "scheduled"),
        ({"statusOfChargerConnection": "3", "chargerState": "5"}, "battery_conditioning"),
        ({"statusOfChargerConnection": "3", "chargerState": "9"}, "waiting_station"),
        ({"statusOfChargerConnection": "3", "chargeSts": "1"}, "scheduled"),
        ({"chargerState": "8"}, "v2l_active"),
        ({"disChargeConnectStatus": "7"}, "v2l_active"),
        ({"statusOfChargerConnection": "5"}, "v2l_connected"),
    ])
    def test_charging_state_table(self, ev, expected):
        assert charging_state(ev) == expected

    def test_v2l_connector_is_not_a_charge_cable(self):
        d = parse_status({"additionalVehicleStatus": {"electricVehicleStatus": {
            "statusOfChargerConnection": "5", "dcDcConnectStatus": "0"}}})
        assert d["is_plugged_in"] is False


# --------------------------------------------------------------------------
# the new fields
# --------------------------------------------------------------------------
class TestParsedFields:
    def test_values_from_the_real_merged_document(self, v1, v2):
        merged = T.merge_sections(T.status_sections(v1), T.status_sections(v2))
        basic = merged.pop("basicVehicleStatus", {})
        d = parse_status({"basicVehicleStatus": basic, "additionalVehicleStatus": merged,
                          "updateTime": v1.get("updateTime")})
        assert d["battery_12v"] == 14.5
        assert d["trip_a"] == 6875.5
        assert d["distance_to_service"] == 18925
        assert d["days_to_service"] == 314
        assert d["gear"] == "p"
        assert d["usage_mode"] == "awake"
        assert d["parking_brake"] is True
        assert d["tyre_warning"] is False
        assert d["charge_port_lid_open"] is True
        assert d["range_20soc"] == 422
        assert d["window_pos_fl"] == 0
        assert d["trunk_unlocked"] is False
        assert all(d[f"door_unlocked_{p}"] is False for p in ("fl", "fr", "rl", "rr"))

    def test_v2_only_fields_arrive_through_the_merge(self, v1, v2):
        only_v1 = parse_status(v1)
        assert only_v1["awake"] is None          # temStatus absent from v1
        merged = T.merge_sections(T.status_sections(v1), T.status_sections(v2))
        d = parse_status({"basicVehicleStatus": merged.pop("basicVehicleStatus", {}),
                          "additionalVehicleStatus": merged})
        assert d["awake"] is not None
        assert d["low_beam"] is not None

    def test_v2l_sentinel_means_unknown(self):
        d = parse_status({"additionalVehicleStatus": {
            "electricVehicleStatus": {"timeToTargetDisCharged": "2047"}}})
        assert d["v2l_time_to_limit"] is None

    def test_tyre_warning_trips_on_any_wheel(self):
        d = parse_status({"additionalVehicleStatus": {
            "maintenanceStatus": {"tyrePreWarningDriverRear": 1}}})
        assert d["tyre_warning"] is True

    def test_empty_document_does_not_raise(self):
        d = parse_status({})
        assert d["is_charging"] is False
        assert d["battery_12v"] is None


class TestStalePowerGating:
    """The cloud does not zero current/power when a charge stops."""

    def test_power_and_current_are_zero_when_stopped(self):
        d = parse_status({"additionalVehicleStatus": {"electricVehicleStatus": {
            "chargerState": "25", "statusOfChargerConnection": "3",
            "chargeIAct": "23.8", "chargeUAct": "224.5"}}})
        assert d["charging_state"] == "stopped_car"
        assert d["is_charging"] is False
        assert d["charge_power_kw"] == 0.0
        assert d["charge_current"] == 0.0
        assert d["charge_voltage"] == 224.5      # the grid is still there

    def test_power_is_reported_while_charging(self):
        d = parse_status({"additionalVehicleStatus": {"electricVehicleStatus": {
            "chargerState": "2", "statusOfChargerConnection": "3",
            "chargeIAct": "23.8", "chargeUAct": "224.5"}}})
        assert d["charge_power_kw"] == pytest.approx(5.34, abs=0.01)
        assert d["charge_current"] == 23.8
