"""GW3 (snc-tsp) access/refresh token lifecycle in tsp.py.

No network: a scripted FakeSession stands in for requests.Session.
"""
from __future__ import annotations

import pytest

from conftest import Resp
from zeekr_7x_cn import tsp as T

GW1_JWT = "jwt-gw1-token"
WEEK = 7 * 86_400


def client(fake_session, script=None, **kw):
    sess = fake_session(script)
    return T.ZeekrTSPClient(GW1_JWT, "dev-1", session=sess, **kw), sess


STATUS_PATH = "/ms-vehicle-status/api/v1.0/vehicle/status/latest"


def status_call(c, vin="LVTDxxx"):
    """One signed vehicle call — the unit the retry logic wraps.

    Not ZeekrTSPClient.vehicle_status(): that deliberately issues two requests
    (v1.0 + v2.0), which would confuse a test about retrying a single one.
    """
    return c._gw3("GET", STATUS_PATH, params={"latest": "", "target": "new"},
                  vin=vin, token=c.gw3_access)


def ok_refresh(access, refresh="refresh-NEW", **extra):
    return lambda call: Resp({"code": "000000",
                              "data": {"accessToken": access, "refreshToken": refresh, **extra}})


# --------------------------------------------------------------------------
# _jwt_exp
# --------------------------------------------------------------------------
class TestJwtExp:
    def test_decodes_exp(self, jwt):
        import time
        assert abs(T._jwt_exp(jwt(3600)) - (time.time() + 3600)) < 2

    def test_tolerates_bearer_prefix(self, jwt):
        assert T._jwt_exp("Bearer " + jwt(60)) is not None

    @pytest.mark.parametrize("bad", ["", "not-a-jwt", "a.b", "x.!!!.y"])
    def test_unreadable_returns_none(self, bad):
        assert T._jwt_exp(bad) is None


# --------------------------------------------------------------------------
# refresh_tsp
# --------------------------------------------------------------------------
class TestRefresh:
    def test_request_shape(self, fake_session, jwt):
        """Endpoint, payload and the verbatim Authorization header."""
        old_access = jwt(10)
        c, sess = client(fake_session, [ok_refresh(jwt(WEEK), expiresIn=1764000000000,
                                                   refreshExpiresIn=1766000000000)],
                         access_token=old_access, refresh_token="refresh-old")
        assert c.refresh_tsp() is True

        call = sess.calls[0]
        assert call["path"] == T.PATH_SNC_REFRESH
        assert call["body"]["refreshToken"] == "refresh-old"
        assert call["body"]["accessToken"] == old_access
        # must match the id the tokens were minted under in snc_login
        assert call["body"]["loginDeviceId"] == T.LOGIN_DEVICE_ID
        # the app sends the GW1 jwt as-is here; no "Bearer " prefix
        assert call["headers"]["Authorization"] == GW1_JWT
        assert call["headers"]["X-SIGNATURE"]

    def test_stores_rotated_pair(self, fake_session, jwt):
        c, _ = client(fake_session, [ok_refresh(jwt(WEEK), expiresIn=1764000000000)],
                      access_token=jwt(10), refresh_token="refresh-old")
        c.refresh_tsp()
        assert c.gw3_refresh == "refresh-NEW"
        assert c.gw3_access != jwt(10)
        assert c.gw3_expires_in == 1764000000000
        assert c.tokens() == {"tsp_access_token": c.gw3_access,
                              "tsp_refresh_token": "refresh-NEW"}

    def test_authorization_is_signed(self, fake_session, jwt):
        """X-SIGNATURE must cover Authorization, or the gateway rejects the call."""
        c, _ = client(fake_session, access_token=jwt(WEEK), refresh_token="r")
        assert "authorization" in T.ZeekrTSPClient.GW3_SIGNED
        sig_a = c._gw3_headers("POST", "/p", None, {"a": 1}, auth=GW1_JWT)["X-SIGNATURE"]
        sig_b = c._gw3_headers("POST", "/p", None, {"a": 1}, auth="other")["X-SIGNATURE"]
        assert sig_a != sig_b

    def test_rejected_token_already_replaced_is_a_noop(self, fake_session, jwt):
        """A second caller must not spend the rotated refresh token again."""
        c, sess = client(fake_session, access_token=jwt(WEEK), refresh_token="r")
        assert c.refresh_tsp(rejected="some-older-token") is True
        assert sess.calls == []

    def test_without_a_pair_returns_false(self, fake_session):
        c, sess = client(fake_session, access_token="a", refresh_token="")
        assert c.refresh_tsp() is False
        assert sess.calls == []

    def test_dead_refresh_token_raises_and_does_not_loop(self, fake_session):
        c, sess = client(fake_session, [lambda call: Resp({"code": "4010103", "msg": "dead"})],
                         access_token="a", refresh_token="r")
        with pytest.raises(T.ZeekrTSPError):
            c.refresh_tsp()
        assert len(sess.calls) == 1


# --------------------------------------------------------------------------
# auto-refresh + retry inside _gw3
# --------------------------------------------------------------------------
class TestAutoRefresh:
    @pytest.mark.parametrize("code", sorted(T.TOKEN_ERROR_CODES))
    def test_token_error_code_triggers_refresh_and_retry(self, fake_session, jwt, code):
        good = jwt(WEEK)
        c, sess = client(fake_session, [
            lambda call: Resp({"code": code, "msg": "token"}),
            ok_refresh(good, "r2"),
            lambda call: Resp({"code": "000000", "data": {"soc": 80}}),
        ], access_token=jwt(10), refresh_token="r1")

        assert status_call(c)["data"] == {"soc": 80}
        assert len(sess.calls) == 3
        # the retry must carry the token we just minted, not the dead one
        assert sess.calls[2]["headers"]["Authorization"] == "Bearer " + good
        assert sess.calls[2]["headers"].get("X-VIN")

    @pytest.mark.parametrize("status", [401, 403])
    def test_http_auth_status_triggers_refresh_and_retry(self, fake_session, jwt, status):
        c, sess = client(fake_session, [
            lambda call: Resp({"msg": "unauthorized"}, status=status),
            ok_refresh(jwt(WEEK), "r3"),
            lambda call: Resp({"code": "000000", "data": {"soc": 42}}),
        ], access_token=jwt(10), refresh_token="r1")
        assert status_call(c, "V")["data"] == {"soc": 42}
        assert len(sess.calls) == 3

    def test_no_refresh_token_means_no_retry(self, fake_session):
        c, sess = client(fake_session, [lambda call: Resp({"code": "4010103", "msg": "x"})],
                         access_token="a", refresh_token="")
        status_call(c, "V")
        assert len(sess.calls) == 1

    def test_ordinary_error_is_not_retried(self, fake_session, jwt):
        """079001 (not authorised for this car) is not a token problem."""
        c, sess = client(fake_session, [lambda call: Resp({"code": "079001", "msg": "nope"})],
                         access_token=jwt(WEEK), refresh_token="r")
        status_call(c, "V")
        assert len(sess.calls) == 1


# --------------------------------------------------------------------------
# ensure_fresh / login
# --------------------------------------------------------------------------
class TestEnsureFresh:
    def test_healthy_token_is_left_alone(self, fake_session, jwt):
        c, sess = client(fake_session, access_token=jwt(WEEK), refresh_token="r")
        assert c.ensure_fresh() is False
        assert sess.calls == []

    def test_refreshes_under_one_day(self, fake_session, jwt):
        c, sess = client(fake_session, [ok_refresh(jwt(WEEK), "r9")],
                         access_token=jwt(600), refresh_token="r")
        assert c.ensure_fresh() is True
        assert len(sess.calls) == 1


class TestLogin:
    def test_resumes_from_stored_pair_without_network(self, fake_session, jwt):
        """The whole point: no GW1 jwt, no SMS, no GW2 hop."""
        c, sess = client(fake_session, access_token=jwt(WEEK), refresh_token="r")
        c.login()
        assert sess.calls == []

    def test_failed_resume_falls_back_to_full_chain(self, fake_session, jwt, monkeypatch):
        c, _ = client(fake_session, [lambda call: Resp({"code": "4010101", "msg": "dead"})],
                      access_token=jwt(10), refresh_token="r")
        monkeypatch.setattr(c, "get_access_code", lambda: "yikat")
        monkeypatch.setattr(c, "ecar_login", lambda code: None)
        monkeypatch.setattr(c, "snc_login",
                            lambda: setattr(c, "gw3_access", "fresh-from-chain"))
        c.login()
        assert c.gw3_access == "fresh-from-chain"


class TestSncLogin:
    """The login request itself must not drift — it is verified against the live gateway."""

    def test_keeps_the_refresh_token(self, fake_session, jwt):
        c, _ = client(fake_session, [ok_refresh(jwt(WEEK), "r-from-login")])
        c.snc_login()
        assert c.gw3_refresh == "r-from-login"

    def test_request_shape_unchanged(self, fake_session, jwt):
        c, sess = client(fake_session, [ok_refresh(jwt(WEEK))])
        c.snc_login()
        call = sess.calls[0]
        assert call["path"] == T.PATH_SNC_LOGIN
        assert call["body"]["token"] == "Bearer " + GW1_JWT
        assert call["body"]["loginDeviceId"] == T.LOGIN_DEVICE_ID
        assert "Authorization" not in call["headers"]
