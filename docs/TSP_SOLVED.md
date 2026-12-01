# Zeekr China TSP (car telemetry + control) — SOLVED (2026-11-27, device-free)

Live cloud vehicle data and remote control for the China app, **no phone / root / bridge**.
Builds on the GW1 auth crack (`GATEWAY_SIGN_SOLVED.md`). Cross-checked against the MIT project
**RexzeLu/zeekr_ha** (`<workdir>`, `custom_components/zeekr_ev/api_sms.py`) and then verified
live against VIN `<YOUR_VIN>`.

## The chain (3 gateways)
```
GW1  api-gw-toc.zeekrlife.com     SHA1        login -> JWT  (see GATEWAY_SIGN_SOLVED.md)
     GET /zeekrlife-mp-auth2/v1/auth/accessCodeList?envType=3   -> data.YIKAT_NEW
GW2  api.zeekrline.com            HMAC-SHA1   secret e83a60805fa54de9bdfcb0f2d6bca757
     POST /auth/account/session/secure?identity_type=zeekr  body {"authCode": YIKAT_NEW}
       -> data.accessToken / userId / clientId / refreshToken
GW3  snc-tsp-api.zeekrlife.com    HMAC-SHA256 secret 890efe3207af95348b95f66b2ee7da04
     POST /ms-user-auth/v1.0/auth/login
       body {identityType:5, token:"Bearer "+JWT, loginDeviceId:"Android-Android SDK built for arm64-26-8.0.0", ...}
       -> data.accessToken   (the TSP token; "Bearer eyJ...")
```

## X-VIN
`X-VIN = base64( AES-128-CBC( VIN, key="a01a6db985a2f5d4", iv="ed446b8b8845013d", PKCS7 ) )`.
(For some capabilities the app mints an opaque per-car X-VIN token the owner pastes in; AES(VIN)
covers plain reads.)

## GW3 signing
```
canonical = "".join(f"{lower_name}:{value}\n" for signed headers, sorted by lower name,
                    dropping x-vin/authorization when empty)
          + escaped_query + "\n"           (if any; sort keys; *->%2A then %2F->/ , %3F->?)
          + base64(md5(body)) + "\n"       (only if body and content-type is application/json)
          + METHOD + "\n" + path
X-SIGNATURE = base64( HMAC_SHA256(SNC_SECRET, canonical) )
```
Signed headers: x-app-id, content-type, x-api-signature-nonce, x-timestamp,
x-api-signature-version, x-project-id, authorization, accept-language, x-vin, x-device-id, x-platform.
GW3 fixed headers: `X-APP-ID=ZEEKRCNCH001M0001`, `AppId=ONEX97FB91F061405`, `X-PROJECT-ID=ZEEKR`,
`X-PLATFORM=APP`, `X-API-SIGNATURE-VERSION=2.0`, `X-P=Android`, body = compact JSON (`separators=(",",":")`).
GW2 signing = HMAC-SHA1 over the lines
`["application/json;responseformat=3", "x-api-signature-nonce:<nonce>", "x-api-signature-version:1.0", "", qs, base64(md5(body)), ts, METHOD, path]`.

## Vehicle endpoints (GW3, token = TSP accessToken)
| What | Method + path |
|---|---|
| Vehicle list | `GET /ms-app-bff/api/v3.0/veh/vehicle-list?needSharedCar=true` (no X-VIN) |
| Status | `GET /ms-vehicle-status/api/v1.0/vehicle/status/latest?latest=&target=new` (X-VIN) |
| Remote control | `POST /ms-remote-control/v1.0/remoteControl/control` body `{command, serviceId, setting:{serviceParameters:[]}}` |

serviceId: climate **ZAF**, lock **RDL**, unlock **RDU**, windows/sunshade **RWS**, horn/flash **RHL**,
charging **RCS**, find car **PCM**.

## Status payload (fields used)
`additionalVehicleStatus.electricVehicleStatus`: `chargeLevel` (SOC %), `distanceToEmptyOnBatteryOnly`
(km), `isCharging`, `isPluggedIn`, `chargerState`, `chargeSts`, `timeToFullyCharged` (min),
`averPowerConsumption`. `basicVehicleStatus`: `engineStatus`, `usageMode`, `speed`,
`position.{latitude,longitude}`.

## Live proof (2026-11-27)
Test account `<YOUR_PHONE>` (car <YOUR_VIN> **shared** to it, `isOwner:false`,
`source:"share"`): `login()` → GW2+GW3 tokens; `vehicle_list()` → 1 car; `vehicle_status()` →
`SOC 78.0%, range 412 km, isCharging false, engine-off, avg 48.2`. Reads work for a shared car even
as non-owner.

## Accounts / limits
- **Reads**: a car shared to a dedicated account works and never kicks the owner's phone app — the
  ideal headless setup.
- **Non-owner refusals**: some SNC interfaces answer `079001 此接口未被授权`; **commands** may need the
  owner account or the app's per-car X-VIN token.
- **GRIC path** (gric-api.geely.com, HMAC-SHA256 key `e70024ed24bda3cbd4a6295ed3fac5aa`): needs an
  un-derivable per-car `x-vehicle-identifier` (owner pastes). Avoid — use SNC/GW3 above.

## Code
`custom_component/zeekr_7x_cn/tsp.py` (`ZeekrTSPClient.login / vehicle_list / vehicle_status /
remote_control`) + standalone `<workdir> Wired into `coordinator.py` → sensors.
