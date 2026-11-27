# Capturing the GRIC tokens (refreshToken + x-vehicle-identifier)

The GRIC auth method needs two values that can only be taken from a **logged-in official app**
(they are minted inside obfuscated native code, so they cannot be generated from scratch):

| Value | What it is | Where it appears |
|---|---|---|
| **refreshToken** | RS256 JWT, the seed for all access tokens (rotates on every refresh, 30-day life) | Response body of `POST /ms-midground-user/api/v1.0/user/auth/get/token` (login) and `…/auth/refresh/token` |
| **x-vehicle-identifier** | per-car, ~44-char base64 capability token the gateway decrypts | A **request header** on any per-vehicle call, e.g. `GET …/ms-vehicle-status/api/v2.0/vehicle/status/latest` |

Both travel over HTTPS to `gric-api.geely.com` / `gric-*-api.geely.com`. So you capture the app's
TLS traffic to those hosts.

> The app pins its TLS certificates, so a proxy's CA alone is **not** enough — you also need to
> defeat pinning. The reliable combo is **rooted Android + Reqable (system CA) + an unpinning
> step**. If you only want reads of a car shared to a second account, the SMS/SNC method needs
> none of this — prefer it unless you specifically need GRIC.

---

## Method A — Reqable on a rooted Android phone (recommended)

**You need:** a rooted Android phone (Magisk) with the Zeekr app installed and logged in.

1. **Install Reqable** (the Android app, from reqable.com or Play Store).
2. **Trust Reqable's CA as a *system* certificate.** In Reqable: *Settings → HTTPS/Certificate →
   Install certificate*. On a rooted device choose **Install to system** (Reqable can do it via
   root, or install the exported cert as a Magisk module / with
   `Magisk → Modules → "Move Certificates"` / `Cert-Fixer`). A *user* cert is **not** enough —
   Android 7+ apps ignore user CAs.
3. **Defeat SSL pinning** (pick one):
   - **LSPosed module** (easiest): install LSPosed (via Magisk/Zygisk), then enable
     **TrustMeAlready** or **JustTrustMe**, scope it to the Zeekr app, reboot.
   - **Frida/objection**: push `frida-server` (arm64, matching your frida version), then
     `objection -g com.zeekrlife.mobile explore` → `android sslpinning disable`, or
     `frida -U -f com.zeekrlife.mobile -l <unpin.js>` with a universal unpin script.
4. **Start capturing** in Reqable, then open the Zeekr app and go to the car page (and pull-to-
   refresh) so it talks to the cloud.
5. In Reqable, **filter the host** `geely.com` (or `gric`). You should now see decrypted requests.
6. **Grab the values:**
   - Open the response of `…/user/auth/get/token` (or `…/auth/refresh/token`) → copy
     `data.refreshToken` (the whole JWT string).
   - Open any `…/ms-vehicle-status/…` request → copy the **`x-vehicle-identifier`** request header.

If Reqable shows `geely.com` connections but bodies stay encrypted / you see TLS errors, pinning
is still active — redo step 3.

## Method B — Reqable desktop + phone through it

1. Run Reqable on your PC; note its IP + proxy port (default 9000).
2. On the phone, set that as the Wi-Fi HTTP proxy, and install Reqable's CA **as a system cert**
   (still needs root) + the pinning bypass from Method A step 3.
3. Capture as above. (Reqable desktop ↔ mobile pairing also works and is convenient.)

## Alternative — read straight from app storage (no MITM, needs root)

The tokens are persisted in the app's private data, so on a rooted phone you can skip proxying:

```
adb shell su -c 'ls -R /data/data/com.zeekrlife.mobile/shared_prefs /data/data/com.zeekrlife.mobile/files'
adb shell su -c 'grep -rilE "refreshToken|vehicle-identifier|gric" /data/data/com.zeekrlife.mobile/'
```

Pull the file that contains them and copy out `refreshToken`. The `x-vehicle-identifier` may also
be cached there; if not, grab it from a captured request (Method A).

---

## Use the captured values

1. In Home Assistant: **Settings → Devices & Services → Add Integration → Zeekr CN → GRIC**.
2. Paste the **refreshToken** (and the **x-vehicle-identifier** — optional at first, but required
   before status/commands work; you can add it later in the entry's options).
3. The integration rotates and persists the refreshToken automatically from then on.

## Notes
- **Rotation / one holder:** each refresh issues a new refreshToken and invalidates the previous
  one in that session. If the phone app refreshes after you, *you* get logged out, and vice-versa
  (`00A17 已在别处登录`). Refreshing the integration ≤ every 7 days keeps the chain alive
  indefinitely — at the cost of the phone app dropping (one holder per session).
- **Per car:** `x-vehicle-identifier` is specific to one vehicle; capture one per car.
- Keep these values secret — the refreshToken is account access.
