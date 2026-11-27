"""Zeekr zeekrlife China API client (auth gateway fully reversed, 2026-11-27).

Pure-Python reproduction of com.zeekrlife.mobile 5.0.8 auth:
  gateway x_ca sign (every request)  ->  secretConfig publicKey
  ->  RSA-encrypt mobile  ->  send SMS  ->  login  ->  jwtToken.

Blocking network I/O; call from HA via hass.async_add_executor_job.
"""
from __future__ import annotations

import base64
import hashlib
import random
import time
import uuid

import requests
from Crypto.Cipher import AES, PKCS1_v1_5
from Crypto.PublicKey import RSA
from Crypto.Util.Padding import pad

from .const import (
    APP_CODE,
    APP_TYPE,
    APP_VERSION,
    BASE_URL,
    LOGIN_URL,
    MSE_TOKEN,
    PLATFORM,
    REQUEST_ORIGINAL,
    RISK_VERSION,
    SECRET_CONFIG_URL,
    SMS_CODE_URL,
    X_CA_KEY,
)

SIGN_SECRET_LITERAL = "APP-SIGN-SECRET-KEY"


class ZeekrAuthError(Exception):
    """Business/transport error from the Zeekr API (carries the server code+msg)."""

    def __init__(self, code: str, msg: str):
        super().__init__(f"{code}: {msg}")
        self.code = code
        self.msg = msg


def _first_and_last(s: str) -> str:
    return (s[0] + s[-1]) if s else ""


def compute_risk_token(ts: str, version: str, model: str, utdid: str) -> str:
    """Port of NteSCSManager.getEncryptSign (static fallback, no SDK)."""
    key = hashlib.md5(
        f"{APP_TYPE}{version}{model}{SIGN_SECRET_LITERAL}{ts}".encode()
    ).hexdigest().upper()
    sha1 = hashlib.sha1(utdid.encode()).hexdigest().lower()
    tail = (
        _first_and_last(APP_TYPE)
        + _first_and_last(version)
        + _first_and_last(model)
        + _first_and_last(SIGN_SECRET_LITERAL)
    )
    ct = AES.new(key.encode(), AES.MODE_ECB).encrypt(pad((sha1 + tail).encode(), 16))
    return "ENC:" + ct.hex().lower()


def gateway_sign() -> dict:
    """x_ca_nonce / x_ca_timestamp / x_ca_sign for the api-gw-toc micro-auth gateway.

    From DefaultInterceptor.doRequest + SHASignUtils.sign:
      sign = SHA1( "".join(sorted([nonce, timestamp, mseToken])) ).hexdigest().UPPER()
    """
    nonce = str(int((random.random() * 9 + 1) * 100000))
    ts = str(int(time.time() * 1000))
    sign = hashlib.sha1("".join(sorted([nonce, ts, MSE_TOKEN])).encode()).hexdigest().upper()
    return {"x_ca_nonce": nonce, "x_ca_timestamp": ts, "x_ca_sign": sign}


class ZeekrCNClient:
    """Minimal, synchronous client for the zeekrlife auth gateway."""

    def __init__(
        self,
        mobile: str,
        region_code: str = "86",
        model: str = "Pixel 6",
        android_sdk: str = "34",
        utdid: str | None = None,
        ip: str = "192.168.1.100",
        jwt_token: str = "",
    ) -> None:
        self.mobile = mobile
        self.region_code = region_code
        self.model = model
        self.android_sdk = android_sdk
        self.utdid = utdid or ("W" + uuid.uuid4().hex[:23])
        self.ip = ip
        self.jwt_token = jwt_token
        self._public_key: str | None = None
        self.s = requests.Session()

    # ----- headers -----
    def _base_headers(self, risk: bool = False) -> dict:
        h = {
            "x_ca_key": X_CA_KEY, "x_gray_code": "", "app_type": APP_TYPE,
            "app_code": APP_CODE, "app_version": APP_VERSION, "phone_model": self.model,
            "phone_version": self.android_sdk, "device_id": self.utdid, "platform": PLATFORM,
            "oaid": "", "Authorization": self.jwt_token or "",
            "request-original": REQUEST_ORIGINAL, "workspaceId": "", "riskVersion": RISK_VERSION,
            "Content-Type": "application/json; charset=utf-8", "User-Agent": "okhttp/4.12.0",
        }
        h.update(gateway_sign())
        if risk:
            ts = str(int(time.time() * 1000))
            h["riskTimeStamp"] = ts
            h["riskToken"] = compute_risk_token(ts, APP_VERSION, self.model, self.utdid)
        return h

    def _check(self, payload: dict) -> dict:
        code = str(payload.get("code"))
        if code != "000000":
            raise ZeekrAuthError(code, payload.get("msg") or "unknown error")
        return payload.get("data") or {}

    # ----- crypto -----
    def _get_public_key(self) -> str:
        if not self._public_key:
            r = self.s.get(BASE_URL + SECRET_CONFIG_URL, headers=self._base_headers(), timeout=30)
            self._public_key = self._check(r.json())["publicKey"]
        return self._public_key

    def _encrypt_mobile(self) -> str:
        """RSA/ECB/PKCS1Padding(mobile) -> base64 NO_WRAP (PhoneCodeViewModel.encryptWithPublicKey)."""
        key = RSA.import_key(base64.b64decode(self._get_public_key()))
        return base64.b64encode(PKCS1_v1_5.new(key).encrypt(self.mobile.encode())).decode()

    # ----- public flow -----
    def send_sms(self) -> None:
        """Send a real SMS verification code. mobile is RSA-encrypted."""
        body = {"mobile": self._encrypt_mobile(), "regionCode": self.region_code}
        r = self.s.post(BASE_URL + SMS_CODE_URL, json=body, headers=self._base_headers(risk=True), timeout=30)
        self._check(r.json())

    def login(self, sms_code: str) -> dict:
        """Complete phone+SMS login. Login uses PLAINTEXT mobile. Returns userInfoDTO; sets self.jwt_token."""
        body = {
            "ip": self.ip, "mobile": self.mobile, "password": "", "smsCode": sms_code,
            "accountPlatformId": "", "longitude": None, "latitude": None,
            "deviceId": self.utdid, "deviceName": self.model, "regionCode": self.region_code,
            "skipSmsCode": 0, "businessType": 0, "channel": 3,
        }
        r = self.s.post(BASE_URL + LOGIN_URL, json=body, headers=self._base_headers(risk=True), timeout=30)
        data = self._check(r.json())
        self.jwt_token = data.get("jwtToken", "")
        return data.get("userInfoDTO") or {}

    def secret_config(self) -> dict:
        """Public GET, no side effects — confirms the gateway signature works."""
        r = self.s.get(BASE_URL + SECRET_CONFIG_URL, headers=self._base_headers(), timeout=30)
        return self._check(r.json())
