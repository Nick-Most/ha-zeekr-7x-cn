"""Zeekr GRIC (Geely 中台) API client — app signature v2.1.

Alternative to the SMS/SNC (tsp.py) path. GRIC is the gateway the *official* app
uses; it serves shared cars without the SNC `079001` refusals. It needs no SMS —
instead the owner supplies two values, pasted from the app / a captured request:

  * refreshToken          — an RS256 JWT; the seed for all access tokens. The
                            server ROTATES it on every refresh, so the new one
                            MUST be persisted (the coordinator saves it back to
                            the config entry).
  * x-vehicle-identifier  — a per-car, 44-char base64 capability token the
                            gateway decrypts. Not derivable offline; required by
                            every per-vehicle route (wrong/absent -> 00A06).

Signing (HMAC-SHA256, base64) and endpoints are ported from the MIT project
RexzeLu/zeekr_ha (api_gric.py). Blocking I/O; call via async_add_executor_job.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid

import requests

HOST_CORE = "gric-api.geely.com"
HOST_TSP = "gric-zhf-api.geely.com"
APP_ID = "GEELYCNCH001M0001"
SIGN_KEY = b"e70024ed24bda3cbd4a6295ed3fac5aa"
SIGNATURE_VERSION = "2.1"
APP_VERSION = "v1.0.0"
PLATFORM = "4"  # x-tsp-platform: 4 = ZEEKR China

SUCCESS = "0"
RELOGIN_CODES = {"00A17", "1018P061"}

SIGNED_HEADERS = (
    "accept-language", "authorization", "x-api-signature-nonce",
    "x-api-signature-version", "x-app-id", "x-app-version", "x-device-brand",
    "x-device-id", "x-device-model", "x-device-os-version", "x-platform",
    "x-sales-platform", "x-tenant-id", "x-timestamp", "x-tsp-platform",
    "x-vehicle-brand", "x-vehicle-identifier", "x-vehicle-series",
)

# remote-control serviceIds (same as SNC/tsp.py)
SERVICE_AC = "ZAF"
SERVICE_LOCK = "RDL"
SERVICE_UNLOCK = "RDU"


class ZeekrGricError(Exception):
    def __init__(self, code, msg):
        super().__init__(f"{code}: {msg}")
        self.code = code
        self.msg = msg


class ZeekrGricAuthError(ZeekrGricError):
    """Token invalid / session needs re-auth."""


def _canonical_query(query: dict | None) -> str:
    if not query:
        return ""
    parts = []
    for k in sorted(query):
        v = query[k]
        parts.append(f"{k}=" if v is None or v == "" else f"{k}={v}")
    return "&".join(parts)


def _encode_body(payload) -> bytes:
    if payload is None:
        return b""
    if isinstance(payload, bytes):
        return payload
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()


def _sign(method: str, path: str, headers: dict, query: dict | None, body: bytes) -> str:
    base = "".join(f"{n}:{headers[n]}\n" for n in sorted(SIGNED_HEADERS) if headers.get(n))
    cq = _canonical_query(query)
    if cq:
        base += cq + "\n"
    if body:
        base += base64.b64encode(hashlib.md5(body).digest()).decode() + "\n"
    base += method.upper() + "\n" + path
    return base64.b64encode(hmac.new(SIGN_KEY, base.encode(), hashlib.sha256).digest()).decode()


class ZeekrGricClient:
    """Synchronous GRIC client."""

    def __init__(self, refresh_token: str, vehicle_identifier: str = "",
                 device_id: str | None = None, access_token: str = "",
                 session: requests.Session | None = None):
        self.refresh_token = refresh_token
        self.access_token = access_token
        self.vehicle_identifier = vehicle_identifier or ""
        self.device_id = device_id or str(uuid.uuid4())
        self.series_b64 = base64.b64encode(b"BX1E").decode()
        self.vehicle_brand = "ZEEKR"
        self.tenant_id = "ZEEKR"
        self.tsp_hosts: dict[str, str] = {}   # vin -> host
        self.s = session or requests.Session()

    # ----- token persistence (coordinator saves these back to the entry) -----
    def tokens(self) -> dict:
        return {"gric_access_token": self.access_token,
                "gric_refresh_token": self.refresh_token,
                "vehicle_identifier": self.vehicle_identifier}

    # ----- headers / request -----
    def _headers(self, with_identifier: bool) -> dict:
        h = {
            "accept-language": "zh_CN", "x-api-signature-version": SIGNATURE_VERSION,
            "x-app-id": APP_ID, "x-app-version": APP_VERSION, "x-device-brand": "GOOGLE",
            "x-device-id": self.device_id, "x-device-model": "Pixel5",
            "x-device-os-version": "Android 14 (API 34)", "x-platform": "Android",
            "x-sales-platform": "ZEEKR", "x-tenant-id": self.tenant_id,
            "x-tsp-platform": PLATFORM, "x-vehicle-brand": self.vehicle_brand,
            "x-vehicle-series": self.series_b64,
        }
        if self.access_token:
            h["authorization"] = self.access_token
        if with_identifier and self.vehicle_identifier:
            h["x-vehicle-identifier"] = self.vehicle_identifier
        return h

    def _request(self, method, host, path, query=None, payload=None, *,
                 with_identifier=True, retry_auth=True, requires_access=True) -> dict:
        if requires_access and not self.access_token:
            # bootstrap: mint one from the refresh token
            if not self.refresh(_from_request=True):
                raise ZeekrGricAuthError("no_access", "GRIC access token unavailable; paste a refreshToken")

        h = self._headers(with_identifier)
        h["x-api-signature-nonce"] = str(uuid.uuid4())
        h["x-timestamp"] = str(time.time_ns() // 1_000_000)
        body = _encode_body(payload)
        signature = _sign(method, path, h, query, body)

        url = f"https://{host}{path}"
        cq = _canonical_query(query)
        if cq:
            url = f"{url}?{cq}"
        sent = {**h, "x-signature": signature,
                "accept": "application/json; charset=UTF-8",
                "content-type": "application/json; charset=UTF-8",
                "accept-encoding": "identity", "user-agent": "okhttp/4.12.0"}
        kw = {"headers": sent, "timeout": 30}
        if body:
            kw["data"] = body
        r = self.s.request(method, url, **kw)
        try:
            result = r.json()
        except Exception:  # noqa: BLE001
            result = {"code": str(r.status_code), "msg": (r.text or "")[:200]}
        if not isinstance(result, dict):
            result = {"code": str(r.status_code), "msg": str(result)[:200]}

        code = str(result.get("code") or "")
        if retry_auth and code in RELOGIN_CODES and self.refresh_token:
            if self.refresh():
                return self._request(method, host, path, query, payload,
                                     with_identifier=with_identifier, retry_auth=False)
            raise ZeekrGricAuthError(code, "session expired; paste a new refreshToken")
        if code in RELOGIN_CODES:
            raise ZeekrGricAuthError(code, result.get("msg") or "session expired")
        return result

    # ----- tokens -----
    def refresh(self, _from_request=False) -> bool:
        """Rotate the token pair. Stores the new access + (rotated) refresh token."""
        if not self.refresh_token:
            return False
        result = self._request(
            "POST", HOST_CORE, "/ms-midground-user/api/v1.0/user/auth/refresh/token",
            payload={"refreshToken": self.refresh_token},
            with_identifier=False, retry_auth=False, requires_access=False)
        data = (result or {}).get("data") or {}
        access = data.get("accessToken")
        if not access:
            return False
        self.access_token = access
        if data.get("refreshToken"):
            self.refresh_token = data["refreshToken"]   # rotation: old one is now dead
        return True

    # ----- vehicle -----
    def vehicle_list(self) -> list:
        """No identifier needed — this is what bootstraps before the owner pastes one."""
        result = self._request("GET", HOST_CORE,
                               "/ms-vehicle-core/api/v1.0/vehicle/favorite-vehicles",
                               {"tspPlatform": PLATFORM}, with_identifier=False)
        entries = (result or {}).get("data")
        if isinstance(entries, dict):
            entries = entries.get("list") or entries.get("vehicles") or []
        if not isinstance(entries, list):
            entries = []
        for e in entries:
            if not isinstance(e, dict):
                continue
            vin = e.get("vin") or e.get("vinCode")
            host = e.get("tspHost")
            if vin and host:
                self.tsp_hosts[vin] = host.replace("https://", "").replace("http://", "").strip("/")
            series = e.get("seriesCode") or e.get("appinnerCode") or e.get("appInnerCode")
            if series:
                self.series_b64 = base64.b64encode(str(series).encode()).decode()
            if e.get("brandCode"):
                self.vehicle_brand = str(e["brandCode"])
            if e.get("tenantId"):
                self.tenant_id = str(e["tenantId"])
        return entries

    def _tsp_host(self, vin: str) -> str:
        return self.tsp_hosts.get(vin, HOST_TSP)

    def vehicle_status(self, vin: str) -> dict:
        result = self._request("GET", self._tsp_host(vin),
                               "/ms-vehicle-status/api/v2.0/vehicle/status/latest",
                               {"latest": "", "target": "new"})
        data = (result or {}).get("data")
        return data if isinstance(data, dict) else {"_code": result.get("code"), "_msg": result.get("msg")}

    def remote_control(self, vin: str, command: str, service_id: str,
                       service_parameters: list | None = None) -> dict:
        payload = {"command": command, "serviceId": service_id,
                   "setting": {"serviceParameters": list(service_parameters or [])}}
        return self._request("POST", self._tsp_host(vin),
                             "/ms-remote-control/api/v1.0/remoteControl/control", None, payload)

    def login(self) -> None:
        """Bootstrap: mint an access token, then load the vehicle list."""
        if not self.refresh():
            raise ZeekrGricAuthError("refresh_failed", "GRIC refreshToken rejected")
        self.vehicle_list()
