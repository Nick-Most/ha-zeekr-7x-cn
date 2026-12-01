# Zeekr 7X (China) — Home Assistant integration

![Zeekr 7X dashboard](assets/dashboard.png)

![Zeekr 7X dashboard](assets/dashboard-2.png)

A native Home Assistant integration for the **China-market Zeekr 7X** (grey import / mainland
car, paired with the Chinese Zeekr app `com.zeekrlife.mobile`, phone + SMS login). It talks to
Zeekr's TSP cloud directly — **no phone, no root, no bridge** — and gives you live telemetry
**and** remote control.

> **Scope:** developed and verified on a **Zeekr 7X with the China-mainland app and TSP
> backend**. Other Zeekr models on the same Chinese backend (001, 009, X, 007) will probably
> work, since the gateway and service IDs are shared — but they are untested here. The
> **European/global Zeekr app is a different backend entirely and is not supported.**

> Unofficial and reverse-engineered: it may break when Zeekr updates their app or backend.
> Use at your own risk.

## Features

- **Config flow**: phone number → SMS code → done (no password; tokens stored in the entry).
- **Live telemetry** (cloud polling): battery %, range, odometer, cabin & exterior temp,
  charger state, power status, speed, 4× tyre pressure **and temperature**, GPS location.
- **Closures**: 4 doors, 4 windows, trunk, frunk, sunroof, central lock, charge-lid.
- **Remote control**: climate (A/C with target temp), defrost, steering-wheel heat, seat
  heat ×4 / vent ×2, windows, sunshade, charging, sentry, lock/unlock, flash, horn & flash.
- **Charging**: live charge figures, charge limit, and a charge schedule in local time.

Platforms: `sensor`, `binary_sensor`, `device_tracker`, `climate`, `lock`, `switch`, `cover`,
`select`, `number`, `time`, `button`.

## How it works (short)

Login mints a JWT on the zeekrlife gateway, which is then exchanged through a 3-gateway chain
into a TSP session that reads status and sends commands. All three request signatures are
reproduced in pure Python. The gory details (and how to re-derive everything when the app
updates) are in [`docs/`](docs/):

- [`docs/GATEWAY_SIGN_SOLVED.md`](docs/GATEWAY_SIGN_SOLVED.md) — the auth-gateway signature
- [`docs/TSP_SOLVED.md`](docs/TSP_SOLVED.md) — the TSP token exchange + vehicle endpoints
- [`docs/RE_PLAYBOOK.md`](docs/RE_PLAYBOOK.md) — re-decompile playbook for future app versions

## Install

### HACS (custom repository)
1. HACS → ⋮ → *Custom repositories* → add `https://github.com/Nick-Most/ha-zeekr-7x-cn`,
   category **Integration**.
2. Install **Zeekr 7X (China)**, restart Home Assistant.
3. Settings → Devices & Services → **Add Integration** → *Zeekr 7X (China)* → enter phone
   (digits only) and region (`86`), then the SMS code.

### Manual
Copy `custom_components/zeekr_7x_cn/` into your HA `config/custom_components/`, restart, then
add the integration from the UI. `pycryptodome` is installed automatically from the manifest.

### Upgrading from `zeekr_cn` (≤ 0.4.0)

The integration domain changed from `zeekr_cn` to `zeekr_7x_cn`. Two ways up:

**A. Clean re-add (simple).** Remove the integration from *Devices & Services*, delete
`config/custom_components/zeekr_cn/`, install this version and add it again. Entity IDs are
rebuilt under the new domain, so dashboards and automations referencing the old IDs need
updating, and you log in again by SMS.

**B. In-place migration (keeps entity IDs, dashboards and saved tokens).** Unique IDs are
VIN-based and carry no domain prefix, so the registries can simply be relabelled:

```bash
ha core stop                                    # HA must not be running
cd /config/.storage
cp core.config_entries core.entity_registry core.device_registry /config/zeekr_backup/
sed -i 's/zeekr_cn/zeekr_7x_cn/g' \
    core.config_entries core.entity_registry core.device_registry
rm -rf /config/custom_components/zeekr_cn       # then copy zeekr_7x_cn/ in its place
ha core start
```

Back up those three files first. Entity IDs, the Lovelace dashboard and the stored access /
refresh tokens all survive, so no new SMS login is needed.

## Authentication — two gateways

When you add the integration you pick one:

### 1. Phone + SMS (SNC gateway) — easiest
Enter your phone number and the SMS code. The integration mints a JWT and exchanges it into a TSP
session. Zeekr allows roughly one app session per account, so this can sign the phone app out — for
a headless setup, share the car to a **second account** and use that (reads of a shared car work;
some commands may require the **owner** account).

The TSP login returns an **access token (~7 days) and a refresh token (~30 days)**, and both are
persisted to the config entry. From then on the integration resumes from that pair: it refreshes
when under a day is left, and refreshes-and-retries once on a `401/403` or a token code
(`4010101` failed, `4010103` expired, `4010201` kicked by another device, `4010202` off). The
refresh token **rotates on every refresh**, so the new one is saved immediately — including when
the request that followed it failed. Refresh keeps working even after the phone app kicks the
gateway JWT, so SMS is normally needed only once. If the refresh token itself expires or is
rejected, re-add the entry.

### 2. GRIC refreshToken (the gateway the official app uses)
No SMS. You paste two values captured from the official app, and the integration talks to GRIC
(`gric-*.geely.com`) — which serves shared cars without the SNC `079001` refusals:

- **refreshToken** — an RS256 JWT. It is the seed for everything; the server **rotates** it on each
  refresh and the integration persists the new one automatically. Capture it from the app's traffic
  (e.g. an HTTPS proxy on `/ms-midground-user/.../user/auth/refresh/token`) or app storage.
- **x-vehicle-identifier** — a per-car, ~44-char base64 capability token the gateway decrypts. It
  is **not derivable offline** — copy it from a captured per-vehicle request header. Without it,
  the vehicle list still loads but status/commands return `00A06`. You can add it later in *Options*.

**How to capture these two values:** see [`docs/GRIC_CAPTURE.md`](docs/GRIC_CAPTURE.md)
(Reqable on a rooted phone + SSL-pinning bypass, or reading them from app storage). The signing
scheme (HMAC-SHA256 v2.1) and endpoints are in [`docs/RE_PLAYBOOK.md`](docs/RE_PLAYBOOK.md); the
work is cross-checked against [`RexzeLu/zeekr_ha`](https://github.com/RexzeLu/zeekr_ha).

## Мова інтерфейсу

Назви сутностей перекладені (`uk`, `en`) і беруться з мови Home Assistant, тому
їх не треба підписувати руками на картках. Переклади лежать у
`custom_components/zeekr_7x_cn/translations/`.

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/pytest
```

`tests/` covers the GW3 token lifecycle (refresh request shape, signing, auto-refresh and retry,
rotation) and the coordinator's config-entry persistence. Home Assistant is stubbed in
`tests/conftest.py`, so no HA install is needed and no test touches the network.

## Credits

Signing constants and the GRIC path were cross-checked against the MIT project
[`RexzeLu/zeekr_ha`](https://github.com/RexzeLu/zeekr_ha). Thanks to that project.

## License

MIT — see [LICENSE](LICENSE).
