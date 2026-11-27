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

    def __init__(self, jwt_token: str, device_id: str, session: requests.Session | None = None):
        self.jwt = jwt_token
        self.device_id = device_id
        self.s = session or requests.Session()
        self.gw2_access = ""
        self.gw2_user_id = ""
        self.gw2_client_id = ""
        self.gw2_refresh = ""
        self.gw3_access = ""   # the TSP token used for all vehicle calls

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

    def _gw3_headers(self, method, path, params, payload, vin="", token=""):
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
        if token:
            h["Authorization"] = self._bearer(token)
        # sign over the headers already placed (X-SIGNATURE empty at this point)
        h["X-SIGNATURE"] = self._sign_gw3(method, path, h, params, payload)
        return h

    def _gw3(self, method, path, params=None, payload=None, vin="", token="") -> dict:
        url = f"{GW3_BASE}{path}"
        headers = self._gw3_headers(method, path, params, payload, vin=vin, token=token)
        r = self.s.request(method, url, params=params, data=_json_body(payload), headers=headers, timeout=30)
        try:
            return r.json()
        except Exception:  # noqa: BLE001
            return {"code": str(r.status_code), "msg": r.text[:200]}

    def snc_login(self, vin: str = "") -> None:
        """Obtain the GW3 TSP accessToken from the GW1 JWT. vin optional (X-VIN)."""
        body = {
            "credential": "", "identifier": "", "identityType": 5,
            "loginDeviceId": LOGIN_DEVICE_ID, "loginDeviceJgId": "", "loginDeviceType": 1,
            "loginPhoneBrand": "Android", "loginPhoneModel": "Android SDK built for arm64",
            "loginSystem": "Android", "token": self._bearer(self.jwt),
        }
        j = self._gw3("POST", "/ms-user-auth/v1.0/auth/login", payload=body, vin=vin)
        if str(j.get("code")) != "000000":
            raise ZeekrTSPError(j.get("code"), j.get("msg") or j.get("message"))
        self.gw3_access = (j.get("data") or {}).get("accessToken", "")

    # ===================== orchestration =====================
    def login(self) -> None:
        """Full chain: accessCode -> GW2 ecar -> GW3 snc_login. Populates gw3_access."""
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

    def vehicle_status(self, vin: str) -> dict:
        j = self._gw3("GET", "/ms-vehicle-status/api/v1.0/vehicle/status/latest",
                      params={"latest": "", "target": "new"}, vin=vin, token=self.gw3_access)
        d = j.get("data")
        return d if isinstance(d, dict) else {"_code": j.get("code"), "_msg": j.get("msg")}

    def remote_control(self, vin: str, command: str, service_id: str, service_parameters: list | None = None) -> dict:
        payload = {"command": command, "serviceId": service_id,
                   "setting": {"serviceParameters": list(service_parameters or [])}}
        return self._gw3("POST", "/ms-remote-control/v1.0/remoteControl/control",
                         payload=payload, vin=vin, token=self.gw3_access)
