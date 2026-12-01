# api-gw-toc gateway "micro-auth" — SOLVED (2026-11-27, device-free, pure Python)

The blocker that stopped a headless Home Assistant integration (`HTTP 401`, `xzk-gw: micro-auth`,
`x-resp-error-code: 4010001` on **every** request, even public GETs) is **cracked**. It is NOT
native NetEase HTProtect — the earlier `native_analysis.md` conclusion was wrong.

## Where it hid
The gateway credential is computed in **plain Java** inside
`com.zeekrlife.sdk.net.interceptor.DefaultInterceptor.doRequest(...)` — the single method `jadx`
silently refused to decompile ("Method not decompiled: instructions count 618"). Recovered by
dumping the smali of that method from `classes5.dex` with **androguard**
(`scratchpad/dump_method.py`). The 15 static headers in `Network.setHeaders()` were a red herring;
`DefaultInterceptor` is an OkHttp interceptor that adds 3 more headers to the builder before
`chain.proceed()`.

## The algorithm
On **every** request the interceptor adds:

```
x_ca_nonce     = (int)((Math.random() * 9 + 1) * 100000)      # integer 100000..999999
x_ca_timestamp = String.valueOf(System.currentTimeMillis())   # ms
x_ca_sign      = SHASignUtils.sign(mseToken, timestamp, nonce)
```

`com.zeekrlife.sdk.net.util.SHASignUtils.sign(a, b, c)`:
```
list = [c, b, a]            # = [nonce, timestamp, mseToken]
Collections.sort(list)      # lexicographic
digest = SHA-1( "".join(list) )
return hex(digest).UPPERCASE
```

`mseToken` = `HttpOptions.getMseToken()` = `Network.MSE`, the hardcoded **prod** value
(`EnvUtilsKt.setEnvironmentParam(...)` always returns its first/prod lambda):
```
MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCz09z6e9WOcNq+nUMX8Vq1Xe2EmJxuR3XbtureDCS90dfkok
```
`x_ca_key` stays the literal string `APP-SIGN-SECRET-KEY`.

(Debug/test builds would use the shorter MSE `...R3Xbture`, but prod is the one above.)

## Python
```python
import hashlib, time, random
MSE = "MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCz09z6e9WOcNq+nUMX8Vq1Xe2EmJxuR3XbtureDCS90dfkok"
def gateway_sign():
    nonce = str(int((random.random()*9 + 1) * 100000))
    ts    = str(int(time.time()*1000))
    sign  = hashlib.sha1("".join(sorted([nonce, ts, MSE])).encode()).hexdigest().upper()
    return {"x_ca_nonce": nonce, "x_ca_timestamp": ts, "x_ca_sign": sign}
```
Baked into `zeekr_7x_cn.py` → `gateway_sign()`, merged into `_base_headers()` on every call.

## Proof (live, no SMS sent)
`GET https://api-gw-toc.zeekrlife.com/zeekrlife-app-user/v1/user/pub/secretConfig`
- **without** the 3 headers → `401`, `xzk-gw: micro-auth`, `x-resp-error-code: 4010001`, empty body
- **with** them → `200 {"code":"000000","msg":"成功","data":{"publicKey":"MIGf...IDAQAB"}}`

## What this changes
- The **rooted-phone + Frida** route (`NEXT_frida_standalone.md`) is **no longer needed**.
- A fully headless integration is possible: phone+SMS login → `jwtToken`, then poll the vehicle
  endpoints (`VehicleNetService.java`) with the jwt + gateway sign on each request.

## Remaining to ship standalone
1. Live **phone+SMS login** (`send_sms()` → `login(code)`): sends a REAL SMS to <YOUR_PHONE>;
   Zeekr allows ~1 session/account, so a fresh login may kick the app's current session — do with
   consent (ideally use the 2nd/shared account, not the daily-driver login).
2. Map **vehicle status + command** endpoints from `com/zeekrlife/vehicle/api/network/VehicleNetService.java`
   (status refresh, lock/unlock, climate, charge) — same signing, plus `Authorization: <jwt>`.
3. Wrap as an **HA custom component** (config_flow phone+SMS, DataUpdateCoordinator every few min),
   then retire the logcat bridge.

## RE environment (on workstation)
- venv `<workdir>`: capstone, lief, androguard, requests, pycryptodome
- smali dumper: `scratchpad/dump_method.py <dex> <Lclass;> <method>`
- `classes5.dex` extracted at `<workdir> decompiled Java at `<workdir>
