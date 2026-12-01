"""Zeekr China TSP client — the full 3-gateway chain (VERIFIED LIVE 2026-11-27).

Turns a working zeekrlife GW1 JWT (see api.py) into a TSP session that can read
vehicle status and send remote-control commands. All three signatures are
reproduced in pure Python and confirmed live:

  GW1  api-gw-toc.zeekrlife.com    SHA1          (login/accessCodeList) -> JWT
  GW2  api.zeekrline.com           HMAC-SHA1     accessCode -> ecar accessToken
  GW3  snc-tsp-api.zeekrlife.com   HMAC-SHA256   snc_login  -> TSP accessToken
       X-VIN = base64(AES-128-CBC(VIN))          vehicle status / remote control

Signing constants/scheme cross-checked against the MIT project RexzeLu/zeekr_ha
(custom_components/zeekr_ev/api_sms.py) and then verified against the live gateway.

NOTE on accounts: the SNC gateway refuses vehicle interfaces for a NON-OWNER
account with code 079001 (此接口未被授权). Use the car-owner account. For some
capabilities the app mints an opaque per-car X-VIN token the owner can paste in;
X-VIN = AES(VIN) (done here) covers plain reads.

Blocking I/O; call via hass.async_add_executor_job.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import threading
import time
import uuid

import requests
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

# --- hosts / secrets (app constants) ---
GW1_HOST = "api-gw-toc.zeekrlife.com"
GW2_BASE = "https://api.zeekrline.com"
GW3_BASE = "https://snc-tsp-api.zeekrlife.com"
LINE_SECRET = "e83a60805fa54de9bdfcb0f2d6bca757"      # GW2 HMAC-SHA1
SNC_SECRET = "890efe3207af95348b95f66b2ee7da04"       # GW3 HMAC-SHA256
AES_KEY = "a01a6db985a2f5d4"                          # X-VIN AES-128-CBC key
AES_IV = "ed446b8b8845013d"
GW3_APP_ID = "ZEEKRCNCH001M0001"
GW3_APPID_HEADER = "ONEX97FB91F061405"
GW3_APP_VERSION = "5.0.5"
LOGIN_DEVICE_ID = "Android-Android SDK built for arm64-26-8.0.0"
# GW1 gateway-sign secret (Network.MSE prod); see api.py / GATEWAY_SIGN_SOLVED.md
_CA_SECRET = (
    "MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCz09z6e9WOcNq+nUMX8Vq1Xe2EmJxuR3Xbture"
    "DCS90dfkok"
)

SUCCESS_CODES = {"000000", "1000"}

_LOGGER = logging.getLogger(__name__)

# GW3 status endpoints. v3.0/v4.0 do not exist (00A01 "404 Not Found", probed
# 2026-12-01); v1.0 and v2.0 both answer and each carries fields the other lacks.
PATH_STATUS_V1 = "/ms-vehicle-status/api/v1.0/vehicle/status/latest"
PATH_STATUS_V2 = "/ms-vehicle-status/api/v2.0/vehicle/status/latest"

# v2.0 is flat (sections at the top level) and renames two of them
_V2_SECTION_ALIASES = {"basic": "basicVehicleStatus",
                       "additionalMaintenanceStatus": "maintenanceStatus"}


def status_sections(doc: dict) -> dict:
    """Normalise either status document to {section: {field: value}}."""
    out: dict[str, dict] = {}
    for key, val in (doc or {}).items():
        if not isinstance(val, dict):
            continue
        if key == "additionalVehicleStatus":
            for sec, fields in val.items():
                if isinstance(fields, dict):
                    out.setdefault(_V2_SECTION_ALIASES.get(sec, sec), {}).update(fields)
        else:
            out.setdefault(_V2_SECTION_ALIASES.get(key, key), {}).update(val)
    return out


def merge_sections(primary: dict, secondary: dict) -> dict:
    """Union of two normalised documents; `primary` wins wherever it has a value.

    Keeping v1.0 authoritative means no existing entity changes its source, and
    v2.0 only fills gaps (loBeam/hiBeam, temStatus.powerMode, stateOfHealth,
    per-seat heat levels) and adds sections v1.0 does not return.
    """
    out = {sec: dict(fields) for sec, fields in primary.items()}
    for sec, fields in (secondary or {}).items():
        target = out.setdefault(sec, {})
        for key, value in fields.items():
            if value in ("", None):
                continue
            if target.get(key) in ("", None):
                target[key] = value
    return out


# Reads that are not part of the status document.
PATH_CHARGE_LIMIT = "/ms-charge-manage/api/v1.0/charge/getLatestSoc"
PATH_DISCHARGE_LIMIT = "/ms-charge-manage/api/v1.0/charge/getLatestDischargeSoc"
PATH_BOOKING_GET = "/ms-charge-manage/api/v2.0/charge/getBookingCharge"
PATH_BOOKING_SET = "/ms-charge-manage/api/v2.0/charge/setBookingCharge"
PATH_QRVS = "/ms-vehicle-status/api/v1.0/vehicle/status/qrvs"

# Commands. RCS (charging/V2L) is NOT on the remote-control path, it has its own.
PATH_CONTROL = "/ms-remote-control/v1.0/remoteControl/control"
PATH_CONTROL_RESULT = "/ms-remote-control/v1.0/remoteControl/queryProcessResult"
PATH_CHARGE_CONTROL = "/ms-charge-manage/api/v1.0/charge/control"

# queryProcessResult verdicts
RESULT_DONE = "done"
RESULT_REJECTED = "rejected"
RESULT_NO_ANSWER = "no_answer"

# GW3 auth endpoints
PATH_SNC_LOGIN = "/ms-user-auth/v1.0/auth/login"
PATH_SNC_REFRESH = "/ms-user-auth/v1.0/auth/refreshToken"

# Envelope codes that mean "this access token is dead" -> refresh once and retry.
#   4010101 TOKEN_FAILED   4010103 TOKEN_EXPIRE
#   4010201 TOKEN_KICK (logged in on another device)   4010202 TOKEN_OFF
TOKEN_ERROR_CODES = {"4010101", "4010103", "4010201", "4010202"}

# --- remote-control serviceIds (from app/docs) ---
SERVICE_AC = "ZAF"          # climate / A/C
SERVICE_LOCK = "RDL"        # door lock
SERVICE_UNLOCK = "RDU"      # door unlock
SERVICE_WINDOWS = "RWS"     # windows / sunshade
SERVICE_HORN_FLASH = "RHL"  # horn & lights
SERVICE_CHARGE = "RCS"      # charging
SERVICE_FIND = "PCM"        # find my car


def _json_body(payload):
    return None if payload is None else json.dumps(payload, separators=(",", ":")).encode()


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def _ts() -> str:
    return str(int(time.time() * 1000))


def _jwt_exp(token: str) -> float | None:
    """`exp` claim (epoch seconds) of a JWT, or None if it is not a readable JWT.

    No signature check -- this only schedules refreshes. The GW3 tokens are
    Keycloak JWTs: access ~7 days, refresh ~30 days.
    """
    parts = (token or "").removeprefix("Bearer ").split(".")
    if len(parts) < 2:
        return None
    seg = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        exp = json.loads(base64.urlsafe_b64decode(seg)).get("exp")
        return float(exp) if exp is not None else None
    except (ValueError, TypeError, base64.binascii.Error):
        return None


class ZeekrTSPError(Exception):
    def __init__(self, code, msg):
        super().__init__(f"{code}: {msg}")
        self.code = code
        self.msg = msg


class ZeekrTSPClient:
    """Full TSP client. Seed it with a working GW1 JWT + utdid, then call login()."""

    GW3_SIGNED = {
        "x-app-id", "content-type", "x-api-signature-nonce", "x-timestamp",
        "x-api-signature-version", "x-project-id", "authorization",
        "accept-language", "x-vin", "x-device-id", "x-platform",
    }

    def __init__(self, jwt_token: str, device_id: str, session: requests.Session | None = None,
                 access_token: str = "", refresh_token: str = ""):
        self.jwt = jwt_token
        self.device_id = device_id
        self.s = session or requests.Session()
        self.gw2_access = ""
        self.gw2_user_id = ""
        self.gw2_client_id = ""
        self.gw2_refresh = ""
        self.gw3_access = access_token   # the TSP token used for all vehicle calls
        self.gw3_refresh = refresh_token  # rotates on every refresh -- always persist
        self.gw3_expires_in: int | None = None
        self.gw3_refresh_expires_in: int | None = None
        # One refresh at a time: the refresh token rotates, so a second concurrent
        # refresh would spend the old one and kill the session.
        self._refresh_lock = threading.Lock()

    # ----- token persistence (the coordinator saves these back to the entry) -----
    def tokens(self) -> dict:
        return {"tsp_access_token": self.gw3_access,
                "tsp_refresh_token": self.gw3_refresh}

    # ===================== GW1 (reuse api.py's gateway_sign) =====================
    def _gw1_sign(self):
        import random
        nonce = str(int((random.random() * 9 + 1) * 100000))
        ts = _ts()
        sign = hashlib.sha1("".join(sorted([nonce, ts, _CA_SECRET])).encode()).hexdigest().upper()
        return {"x_ca_nonce": nonce, "x_ca_timestamp": ts, "x_ca_sign": sign}

    def _gw1_headers(self):
        h = {
            "x_ca_key": "APP-SIGN-SECRET-KEY", "x_gray_code": "", "app_type": "android",
            "app_code": "toc_android_zeekrapp", "app_version": "5.0.8",
            "phone_model": "Pixel 6", "phone_version": "34", "device_id": self.device_id,
            "platform": "ANDROID", "oaid": "", "Authorization": self.jwt,
            "request-original": "zeekr-app", "workspaceId": "prod", "riskVersion": "1",
            "Content-Type": "application/json; charset=utf-8", "User-Agent": "okhttp/4.12.0",
        }
        h.update(self._gw1_sign())
        return h

    def get_access_code(self) -> str:
        r = self.s.get(
            f"https://{GW1_HOST}/zeekrlife-mp-auth2/v1/auth/accessCodeList",
            params={"envType": 3}, headers=self._gw1_headers(), timeout=30,
        )
        j = r.json()
        if str(j.get("code")) != "000000":
            raise ZeekrTSPError(j.get("code"), j.get("msg"))
        yikat = (j.get("data") or {}).get("YIKAT_NEW")
        if not yikat:
            raise ZeekrTSPError("no_yikat", "accessCodeList returned no YIKAT_NEW")
        return yikat

    # ===================== GW2 (HMAC-SHA1) =====================
    def _sign_gw2(self, method, path, params, payload, ts, nonce):
        body_b64 = _b64(hashlib.md5(_json_body(payload) or b"").digest())
        qs = "&".join(f"{k}={v}" for k, v in sorted((params or {}).items()))
        signing = "\n".join([
            "application/json;responseformat=3", f"x-api-signature-nonce:{nonce}",
            "x-api-signature-version:1.0", "", qs, body_b64, ts, method.upper(), path,
        ])
        return _b64(hmac.new(LINE_SECRET.encode(), signing.encode(), hashlib.sha1).digest())

    def _gw2_headers(self, method, path, params, payload):
        ts = _ts()
        nonce = uuid.uuid4().hex.upper()
        h = {
            "content-type": "application/json", "x-api-signature-version": "1.0",
            "x-app-id": "ZEEKRAPP",
            "user-agent": "ZeekrLife/4.0.2 (iPhone; iOS 17.4.1; Scale/3.00)",
            "x-device-model": "iPhone", "x-device-manufacture": "Apple", "x-agent-type": "iOS",
            "x-device-type": "mobile", "platform": "NON-CMA", "x-env-type": "production",
            "accept-language": "zh-Hans-CN;q=1, en-CN;q=0.9", "x-agent-version": "17.4.1",
            "accept": "application/json;responseformat=3", "x-device-brand": "Apple",
            "x-operator-code": "ZEEKR", "x-device-identifier": self.device_id,
            "authorization": self.gw2_access or "", "x-client-id": self.gw2_client_id or "",
            "x-timestamp": ts, "x-api-signature-nonce": nonce,
        }
        h["x-signature"] = self._sign_gw2(method, path, params, payload, ts, nonce)
        return h

    def ecar_login(self, auth_code: str) -> None:
        path = "/auth/account/session/secure"
        params = {"identity_type": "zeekr"}
        payload = {"authCode": auth_code}
        r = self.s.post(
            f"{GW2_BASE}{path}?identity_type=zeekr", data=_json_body(payload),
            headers=self._gw2_headers("POST", path, params, payload), timeout=30,
        )
        j = r.json()
        if str(j.get("code")) not in SUCCESS_CODES:
            raise ZeekrTSPError(j.get("code"), j.get("msg"))
        d = j.get("data") or {}
        self.gw2_access = d.get("accessToken", "")
        self.gw2_user_id = d.get("userId") or ""
        self.gw2_client_id = d.get("clientId") or ""
        self.gw2_refresh = d.get("refreshToken") or ""

    def vehicle_list_gw2(self) -> list:
        path = "/device-platform/user/vehicle/secure"
        params = {"id": self.gw2_user_id or "", "needSharedCar": 1}
        r = self.s.get(
            f"{GW2_BASE}{path}", params=params,
            headers=self._gw2_headers("GET", path, params, None), timeout=30,
        )
        j = r.json()
        d = j.get("data") or {}
        return d.get("list", []) if isinstance(d, dict) else []

    # ===================== GW3 (HMAC-SHA256) =====================
    @staticmethod
    def _gw3_escape_query(params):
        if not params:
            return ""
        return "&".join(
            f"{k}=" + str(params[k]).replace("*", "%2A").replace("%2F", "/").replace("%3F", "?")
            for k in sorted(params)
        )

    def _sign_gw3(self, method, path, headers, params, payload):
        lines = []
        for k in sorted(headers, key=str.lower):
            lo = k.lower()
            if lo not in self.GW3_SIGNED:
                continue
            val = headers[k]
            if lo in ("x-vin", "authorization") and not val:
                continue
            lines.append(f"{lo}:{val}\n")
        q = self._gw3_escape_query(params)
        qp = q + "\n" if q else ""
        ctype = headers.get("Content-Type", headers.get("content-type", "")).lower()
        body = _json_body(payload)
        bp = _b64(hashlib.md5(body).digest()) + "\n" if (body is not None and "application/json" in ctype) else ""
        canon = "".join(lines) + qp + bp + method.upper() + "\n" + path
        return _b64(hmac.new(SNC_SECRET.encode(), canon.encode(), hashlib.sha256).digest())

    @staticmethod
    def _encrypt_vin(vin: str) -> str:
        return _b64(AES.new(AES_KEY.encode(), AES.MODE_CBC, AES_IV.encode()).encrypt(pad(vin.encode(), 16)))

    @staticmethod
    def _bearer(token: str) -> str:
        if not token:
            return ""
        return token if token.startswith("Bearer ") else "Bearer " + token

    def _gw3_headers(self, method, path, params, payload, vin="", token="", auth=None):
        ts = _ts()
        nonce = str(uuid.uuid4())
        h = {
            "X-APP-ID": GW3_APP_ID, "AppId": GW3_APPID_HEADER, "X-TIMESTAMP": ts,
            "X-API-SIGNATURE-VERSION": "2.0", "X-SIGNATURE": "", "Accept-Language": "en-US",
            "Accept-Encoding": "gzip", "Content-Type": "application/json; charset=UTF-8",
            "X-PROJECT-ID": "ZEEKR", "X-P": "Android", "X-DEVICE-ID": self.device_id,
            "X-APP-OS-VERSION": GW3_APP_VERSION, "X-PLATFORM": "APP",
            "X-API-SIGNATURE-NONCE": nonce, "User-Agent": "okhttp/4.12.0",
        }
        if vin:
            h["X-VIN"] = self._encrypt_vin(vin)
        if auth is not None:
            # verbatim Authorization (refresh sends the GW1 jwt as-is, like the app)
            if auth:
                h["Authorization"] = auth
        elif token:
            h["Authorization"] = self._bearer(token)
        # sign over the headers already placed (X-SIGNATURE empty at this point)
        h["X-SIGNATURE"] = self._sign_gw3(method, path, h, params, payload)
        return h

    def _gw3_once(self, method, path, params, payload, vin, token, auth):
        url = f"{GW3_BASE}{path}"
        headers = self._gw3_headers(method, path, params, payload, vin=vin, token=token, auth=auth)
        r = self.s.request(method, url, params=params, data=_json_body(payload), headers=headers, timeout=30)
        try:
            return r.json(), r.status_code
        except Exception:  # noqa: BLE001
            return {"code": str(r.status_code), "msg": r.text[:200]}, r.status_code

    def _gw3(self, method, path, params=None, payload=None, vin="", token="",
             auth=None, auto_refresh: bool = True) -> dict:
        """Signed GW3 call. An expired/kicked access token (HTTP 401/403 or a
        token code in the envelope) triggers one refresh and one retry."""
        j, status = self._gw3_once(method, path, params, payload, vin, token, auth)
        if not auto_refresh or auth is not None or not self.gw3_refresh:
            return j
        if status not in (401, 403) and str(j.get("code")) not in TOKEN_ERROR_CODES:
            return j
        used = token or self.gw3_access
        _LOGGER.debug("GW3 %s rejected (%s/%s); refreshing token", path, status, j.get("code"))
        if not self.refresh_tsp(rejected=used):
            return j
        if token and token == used:
            token = self.gw3_access          # retry with the token we just minted
        j, _ = self._gw3_once(method, path, params, payload, vin, token, auth)
        return j

    def snc_login(self, vin: str = "") -> None:
        """Obtain the GW3 TSP accessToken from the GW1 JWT. vin optional (X-VIN)."""
        body = {
            "credential": "", "identifier": "", "identityType": 5,
            "loginDeviceId": LOGIN_DEVICE_ID, "loginDeviceJgId": "", "loginDeviceType": 1,
            "loginPhoneBrand": "Android", "loginPhoneModel": "Android SDK built for arm64",
            "loginSystem": "Android", "token": self._bearer(self.jwt),
        }
        j = self._gw3("POST", PATH_SNC_LOGIN, payload=body, vin=vin, auto_refresh=False)
        if str(j.get("code")) != "000000":
            raise ZeekrTSPError(j.get("code"), j.get("msg") or j.get("message"))
        self._store_tsp_tokens(j.get("data") or {}, PATH_SNC_LOGIN)

    def _store_tsp_tokens(self, data: dict, path: str) -> None:
        access = data.get("accessToken")
        if not access:
            raise ZeekrTSPError("no_token", f"no accessToken in {path} response")
        self.gw3_access = str(access)
        if data.get("refreshToken"):
            self.gw3_refresh = str(data["refreshToken"])
        for key, attr in (("expiresIn", "gw3_expires_in"),
                          ("refreshExpiresIn", "gw3_refresh_expires_in")):
            if data.get(key) is not None:
                try:
                    setattr(self, attr, int(data[key]))
                except (TypeError, ValueError):
                    pass

    def refresh_tsp(self, rejected: str | None = None) -> bool:
        """Rotate the GW3 token pair. Returns True if a usable access token is in hand.

        `rejected` = the access token a call was refused with. If another caller
        already replaced it, there is nothing to do -- refreshing again would
        spend the rotated refresh token for nothing.

        This works even when the GW1 jwt has been kicked, so it is the only thing
        standing between a 7-day token and a fresh SMS login.
        """
        with self._refresh_lock:
            if rejected is not None and self.gw3_access != rejected:
                return True
            if not (self.gw3_refresh and self.gw3_access):
                return False
            body = {
                "loginDeviceType": 1, "loginDeviceId": LOGIN_DEVICE_ID,
                "loginPhoneBrand": "Android", "loginSystem": "Android",
                "refreshToken": self.gw3_refresh, "accessToken": self.gw3_access,
            }
            j = self._gw3("POST", PATH_SNC_REFRESH, payload=body,
                          auth=self.jwt, auto_refresh=False)
            if str(j.get("code")) != "000000":
                raise ZeekrTSPError(j.get("code"), j.get("msg") or "refreshToken rejected")
            self._store_tsp_tokens(j.get("data") or {}, PATH_SNC_REFRESH)
            return True

    def access_ttl(self) -> float | None:
        """Seconds until the GW3 access token expires (None if not decodable)."""
        exp = _jwt_exp(self.gw3_access)
        return None if exp is None else exp - time.time()

    def ensure_fresh(self, min_ttl: float = 86_400) -> bool:
        """Refresh if the access token expires within `min_ttl` seconds."""
        ttl = self.access_ttl()
        if ttl is not None and ttl > min_ttl:
            return False
        before = self.gw3_access
        self.refresh_tsp(rejected=before)
        return self.gw3_access != before

    # ===================== orchestration =====================
    def login(self) -> None:
        """Get a usable GW3 session.

        Preferred: resume from a stored access/refresh pair -- no GW1 jwt needed,
        so it survives the phone app kicking us off the gateway. Falls back to the
        full chain (accessCode -> GW2 ecar -> GW3 snc_login) off the stored jwt.
        """
        if self.gw3_access and self.gw3_refresh:
            try:
                self.ensure_fresh()
                return
            except (ZeekrTSPError, requests.RequestException) as err:
                _LOGGER.info("TSP token resume failed (%s); falling back to full login", err)
        yikat = self.get_access_code()
        self.ecar_login(yikat)
        self.snc_login()

    # ===================== vehicle =====================
    def vehicle_list(self) -> list:
        j = self._gw3("GET", "/ms-app-bff/api/v3.0/veh/vehicle-list",
                      params={"needSharedCar": "true"}, token=self.gw3_access or self.jwt)
        d = j.get("data")
        if isinstance(d, list):
            return d
        if isinstance(d, dict):
            return d.get("list") or d.get("vehicles") or []
        return []

    def _status_doc(self, vin: str, path: str, latest: str) -> dict | None:
        j = self._gw3("GET", path, params={"latest": latest, "target": "new"},
                      vin=vin, token=self.gw3_access)
        d = j.get("data")
        if isinstance(d, dict) and d:
            return d
        _LOGGER.debug("status %s returned %s/%s", path, j.get("code"), j.get("msg"))
        return None

    def vehicle_status(self, vin: str) -> dict:
        """Merged v1.0 + v2.0 status, reassembled into the v1.0 nested shape.

        Neither version is a superset: v1.0 alone has winStatus*, doorPos*,
        the raw tyre pressures and the 20/100 % range estimates, while v2.0 alone
        has the beams, powerMode, battery state-of-health and seat heat levels.
        A failure of either one is not fatal -- the other still gives a document.
        """
        doc1 = self._status_doc(vin, PATH_STATUS_V1, "")
        try:
            doc2 = self._status_doc(vin, PATH_STATUS_V2, "false")
        except (ZeekrTSPError, requests.RequestException) as err:
            _LOGGER.debug("v2.0 status unavailable: %s", err)
            doc2 = None
        if doc1 is None and doc2 is None:
            return {"_code": "no_status", "_msg": "neither v1.0 nor v2.0 returned a document"}

        merged = status_sections(doc1 or {})
        if doc2 is not None:
            merged = merge_sections(merged, status_sections(doc2))
        basic = merged.pop("basicVehicleStatus", {})
        return {
            "basicVehicleStatus": basic,
            "additionalVehicleStatus": merged,
            "updateTime": (doc1 or {}).get("updateTime") or (doc2 or {}).get("updateTime"),
        }

    def charge_limit(self, vin: str) -> float | None:
        """Target state of charge, in percent, or None when not set.

        The cloud reports it as percent x 10 (``"800"`` = 80 %), and 0 means the
        car has no limit stored. This is what ``timeToFullyCharged`` counts down
        to -- it is not time to 100 %.
        """
        j = self._gw3("GET", PATH_CHARGE_LIMIT, vin=vin, token=self.gw3_access)
        if str(j.get("code")) != "000000":
            _LOGGER.debug("getLatestSoc returned %s/%s", j.get("code"), j.get("msg"))
            return None
        try:
            value = float((j.get("data") or {}).get("soc")) / 10
        except (TypeError, ValueError):
            return None
        return value or None

    def qrvs(self, vin: str) -> dict:
        """Live charging figures the status document does not carry (speed, power)."""
        j = self._gw3("GET", PATH_QRVS, vin=vin, token=self.gw3_access)
        d = j.get("data")
        return d if isinstance(d, dict) else {}

    def discharge_limit(self, vin: str) -> float | None:
        """V2L discharge floor, percent (cloud reports percent x 10); None if unset."""
        j = self._gw3("GET", PATH_DISCHARGE_LIMIT, vin=vin, token=self.gw3_access)
        if str(j.get("code")) != "000000":
            return None
        try:
            return float((j.get("data") or {}).get("soc")) / 10 or None
        except (TypeError, ValueError):
            return None

    def booking(self, vin: str) -> dict:
        """Charge schedule as the car stores it. Times are in the CAR's clock."""
        j = self._gw3("GET", PATH_BOOKING_GET, vin=vin, token=self.gw3_access)
        d = j.get("data")
        return d if isinstance(d, dict) else {}

    def set_booking(self, vin: str, setting: dict) -> dict:
        """ZAZ rewrites the WHOLE schedule, so `setting` must be the complete one."""
        return self._gw3("POST", PATH_BOOKING_SET, vin=vin, token=self.gw3_access,
                         payload={"serviceId": "ZAZ", "bookingDetailSetting": setting})

    def remote_control(self, vin: str, command: str, service_id: str,
                       service_parameters: list | None = None) -> dict:
        payload: dict = {"serviceId": service_id}
        if command is not None:
            payload["command"] = command
        if service_parameters is not None:
            payload["setting"] = {"serviceParameters": list(service_parameters)}
        # RCS (charging / V2L) goes to charge-manage, every other service to
        # remote-control. Confirmed 2026-12-01: RCS on the remote-control path is
        # refused by the gateway with 037000 "parameter is incorrect".
        path = PATH_CHARGE_CONTROL if service_id == "RCS" else PATH_CONTROL
        return self._gw3("POST", path, payload=payload, vin=vin, token=self.gw3_access)

    def command_result(self, vin: str, session_id: str) -> str | None:
        """One poll of a command's verdict: done / rejected, or None while pending."""
        j = self._gw3("GET", PATH_CONTROL_RESULT, params={"sessionId": session_id},
                      vin=vin, token=self.gw3_access)
        status = str(((j.get("data") or {}) if isinstance(j.get("data"), dict) else {}).get("status"))
        if status == "1":
            return RESULT_DONE
        if status == "2":
            return RESULT_REJECTED
        return None
