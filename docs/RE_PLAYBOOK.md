# Zeekr zeekrlife app — Reverse-Engineering Playbook (re-run on every app update)

**Purpose:** when `com.zeekrlife.mobile` updates and the HA integration breaks, follow this to
re-derive the auth and update `zeekr_7x_cn.py` / the custom component. This is the exact method that
cracked 5.0.8-ru.60 on 2026-11-27. Keep it with the APK and the client.

Everything here is **static** (no device, no root, no Frida). It worked because the critical auth
logic is in readable Java/Kotlin + a few hardcoded constants — only the values tend to change
between versions, not the shape.

---

## 0. Why re-check at all
Version-sensitive things that have broken or could break on an update:
- **MSE token** (the gateway-sign secret) — a hardcoded string; may rotate.
- **Gateway sign algorithm** (nonce/timestamp/sign recipe) — stable so far, but verify.
- **Header set** sent by `Network.setHeaders` (names/`app_version`/`app_code`).
- **Mobile encryption** scheme (RSA vs AES, padding, base64 flag).
- **Login body** field names / which fields are encrypted vs plaintext.
- **Endpoint paths** (`/zeekrlife-app-user/v1/...`).
- The **galaxy TSP gateway** (car data) — still unsolved; see §6.

---

## 1. Tooling (one-time, already on the workstation)
- Python venv `<workdir>` with: `capstone lief androguard requests pycryptodome pyelftools`
  (recreate: `python3 -m venv <workdir> && <workdir>/bin/pip install capstone lief androguard requests pycryptodome pyelftools`)
- **jadx** (GUI or CLI) for the Java decompile. NOTE: jadx is sometimes auto-blocked by the Claude
  safety classifier — if so, the user runs it in a plain terminal, not through Claude.
- `unzip`, `readelf`, `strings` (system).
- Smali dumper for methods jadx can't decompile: `scratchpad/dump_method.py` (androguard-based),
  kept in this folder as `dump_method.py`.

## 2. Get the new APK + decompile
```
# APK (bundle: split per-ABI; keep the base + arm64 config). Save to ~/zeekr.apk
# Java:
jadx -d <workdir> ~/zeekr.apk            # produces <workdir> + resources
# (if GUI: export Gradle/sources). Big app → takes minutes, some methods fail (expected).
```

## 3. Re-derive the AUTH GATEWAY sign  (api-gw-toc.zeekrlife.com, the 4010001 blocker)
The sign is built in the OkHttp interceptor, **not** in `Network.setHeaders`. On 5.0.8 it was
`com.zeekrlife.sdk.net.interceptor.DefaultInterceptor.doRequest` — and **jadx fails to decompile
that method** ("Method not decompiled"). Recover it from smali:
```
cd <workdir>
# find the interceptor added to the OkHttp client:
grep -rl 'addInterceptor' com/zeekrlife/sdk/net/retrofit/
# read RetrofitInstance.buildClient -> which interceptor class is added (e.g. DefaultInterceptor)
# that class notes its dex, e.g. "classes5.dex". Extract just that dex:
mkdir -p <workdir> && (cd <workdir> && unzip -o ~/zeekr.apk classesN.dex)
# dump the un-decompiled method's smali:
<workdir>/bin/python -I dump_method.py <workdir> \
    'Lcom/zeekrlife/sdk/net/interceptor/DefaultInterceptor;' doRequest
```
In the smali look for `header("x_ca_nonce"/"x_ca_timestamp"/"x_ca_sign", ...)` and the sign call.
On 5.0.8 it was `SHASignUtils.sign(mseToken, timestamp, nonce)` where
`SHASignUtils.sign(a,b,c)` = `SHA1("".join(sorted([c,b,a]))).hex().UPPER()` and
`nonce = (int)((Math.random()*9 + 1) * 100000)`, `timestamp = currentTimeMillis()`.
Confirm `SHASignUtils` (search `grep -rl 'SHA-1' com/zeekrlife/sdk/net/util/`) hasn't changed.

## 4. Re-extract the MSE token (gateway-sign secret)
```
grep -rn 'setMseToken' com/zeekrlife/base/network/Network.java      # -> MSE var
# read Network.MSE / MSE$lambda$1 (prod) : a hardcoded "MIGf..." string. Copy it verbatim.
# EnvUtilsKt.setEnvironmentParam always returns the FIRST (prod) lambda -> use lambda$1.
```
Also note `x_ca_key` value (was literal `"APP-SIGN-SECRET-KEY"`).

**VERIFY (no SMS):** run the probe — unsigned must 401 `4010001`, signed must 200:
```
GET https://api-gw-toc.zeekrlife.com/zeekrlife-app-user/v1/user/pub/secretConfig
```
(see `verify_gw_sign.py` in scratchpad / adapt). If signed→200 `{"code":"000000"}`, the sign is correct.

## 5. Re-derive the LOGIN flow
```
# endpoints:
grep -rn 'pub/sms/authCode\|pub/login/mobile\|pub/secretConfig' com/zeekrlife/login/network/LoginNetworkService.java
# mobile encryption:
grep -rn 'encryptWithPublicKey' com/zeekrlife/login/viewmodel/PhoneCodeViewModel.java
#   -> confirm: RSA/ECB/PKCS1Padding, X509 pubkey from secretConfig, Base64.encodeToString(...,2)=NO_WRAP
# which fields are encrypted vs plaintext — CRUCIAL, this bit people up:
#   SMS authCode body: mobile = ENCRYPTED  (SmsAuthCodeReq)
#   login body:        mobile = PLAINTEXT  (PhoneCodeActivity.phone, validated len>=11)  <-- NOT encrypted
grep -rn 'new MobileLoginRequest' com/zeekrlife/login/view/     # -> field order + which are default
```
Login body fields (5.0.8): `ip`(non-empty!), `mobile`(plaintext), `password`(""), `smsCode`,
`accountPlatformId`(""), `longitude/latitude`(null), `deviceId`(utdid), `deviceName`(model),
`regionCode`, `skipSmsCode`(0), `businessType`(0), `channel`(3). Server error map:
`000005 ip不能为空`, `300038 手机号解密失败`(mobile not encrypted on an endpoint that wants it),
`700001 验证码错误`(wrong code OR mobile encrypted where plaintext expected),
`700002 验证码过期`(code expired — request a fresh one).

## 6. The TSP gateway (car telemetry/commands) — SOLVED 2026-11-27
> SOLVED: it was NOT galaxy-api-gw-toc.geely.com. It is the GW1->GW2->GW3 token-exchange
> chain (api.zeekrline.com + snc-tsp-api.zeekrlife.com). Full recipe in TSP_SOLVED.md; code
> in custom_component/zeekr_7x_cn/tsp.py. On an app update, re-verify the GW2/GW3 secrets
> (_LINE_SECRET, _SNC_SECRET, _AES_KEY/_IV, X-APP-ID, AppId) by grepping the decompiled app
> or diffing against RexzeLu/zeekr_ha. The legacy (pre-2026-11-27) notes below are kept for history:
Car status/control endpoints are on **`https://galaxy-api-gw-toc.geely.com/`** (`ApiHostUtil.getNewHost`),
services in `com/geely/snc/basevehicle`, `com/zeekrlife/vehicle/one/api`, families
`ms-vehicle-status` / `ms-remote-control` / `ms-charge-manage` / `ms-tsp-user-vehicle`.
Signing is the `com.geely.rxhttp` + `com.geely.lynkco.kit.gateway` SDK (an `appKey`+`timestamp`
sign), **not yet reversed**. To crack it next time:
```
grep -rl 'implements Interceptor\|intercept(' com/geely/rxhttp com/geely/lynkco  # find the signer
grep -rn 'appKey\|timestamp\|sign\|Sign\|HMAC\|SHA\|secret' com/geely/lynkco/kit/gateway
# also find how the galaxy TOKEN is obtained from the zeekrlife JWT (token exchange?):
grep -rn 'accessCode\|auth2\|galaxyToken\|tspToken\|getToken' com/zeekrlife/vehicle com/geely
```
A valid zeekrlife JWT alone returns 404 at bare `ms-*` paths → need the right host/path prefix +
that gateway's own signature. Until solved, car telemetry stays on the **logcat MQTT bridge**
(`bridge.py`).

## 7. Update the integration
1. Patch constants/algorithm in `custom_component/zeekr_7x_cn/api.py` (+ standalone `zeekr_7x_cn.py`):
   `MSE_TOKEN`, `APP_VERSION`, any changed endpoint/field/encryption.
2. Re-run the no-SMS verify (step 4). Then a full SMS+login test on the **test account**
   (`<YOUR_PHONE>`, per user — not the primary/car account).
3. Bump `manifest.json` version; restart HA; re-add or reload the integration.

## 8. Anchors — exact files to re-open each time (5.0.8 names)
| What | File |
|---|---|
| Base URL, headers, MSE token | `com/zeekrlife/base/network/Network.java` |
| Gateway sign (in interceptor) | `com/zeekrlife/sdk/net/interceptor/DefaultInterceptor.java` (method via smali) |
| Sign hash | `com/zeekrlife/sdk/net/util/SHASignUtils.java` |
| Env selection (prod lambda) | `com/zeekrlife/base/utils/EnvUtilsKt.java` |
| Endpoints (auth) | `com/zeekrlife/login/network/LoginNetworkService.java` |
| Mobile RSA encryption | `com/zeekrlife/login/viewmodel/PhoneCodeViewModel.java` |
| Login body construction | `com/zeekrlife/login/view/PhoneCodeActivity*.java` |
| Native key vault (unused for auth) | `com/zeekrlife/sdk/security/SecurityUtils.java` → `libZeekrSecurity.so` |
| Galaxy host | `com/geely/galaxy/network/util/ApiHostUtil.java` |

> Lesson from 5.0.8: the one method that mattered (`DefaultInterceptor.doRequest`) was the one
> jadx silently refused to decompile, and an earlier pass wrongly blamed native HTProtect. If an
> auth secret seems "missing from Java", dump the suspect interceptor's **smali** before concluding
> it's native.
