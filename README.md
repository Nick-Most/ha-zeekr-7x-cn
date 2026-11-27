# Zeekr CN — Home Assistant integration

![Zeekr CN dashboard](assets/dashboard.png)

A native Home Assistant integration for the **China-market Zeekr app** (`com.zeekrlife.mobile`,
phone + SMS login). It talks to Zeekr's TSP cloud directly — **no phone, no root, no bridge** —
and gives you live telemetry **and** remote control.

> Grey-import / China-mainland cars only. This is unofficial, reverse-engineered, and may break
> when Zeekr updates their app or backend. Use at your own risk.

## Features

- **Config flow**: phone number → SMS code → done (no password; tokens stored in the entry).
- **Live telemetry** (cloud polling): battery %, range, odometer, cabin & exterior temp,
  charger state, power status, speed, 4× tyre pressure **and temperature**, GPS location.
- **Closures**: 4 doors, 4 windows, trunk, frunk, sunroof, central lock, charge-lid.
- **Remote control**: climate (A/C with target temp), defrost, steering-wheel heat, seat
  heat ×4 / vent ×2, windows, sunshade, charging, sentry, lock/unlock, flash, horn & flash.

Platforms: `sensor`, `binary_sensor`, `device_tracker`, `climate`, `lock`, `switch`, `cover`,
`select`, `button`.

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
1. HACS → ⋮ → *Custom repositories* → add this repo, category **Integration**.
2. Install **Zeekr CN**, restart Home Assistant.
3. Settings → Devices & Services → **Add Integration** → *Zeekr CN* → enter phone (digits only)
   and region (`86`), then the SMS code.

### Manual
Copy `custom_components/zeekr_cn/` into your HA `config/custom_components/`, restart, then add
the integration from the UI. `pycryptodome` is installed automatically from the manifest.

## Accounts

Zeekr allows roughly one app session per account, so logging in here can sign the phone app out.
For a headless setup, share the car to a **second account** and use that — reads of a shared car
work fine. Some remote commands may require the **owner** account.

## Credits

Signing constants and the GRIC path were cross-checked against the MIT project
[`RexzeLu/zeekr_ha`](https://github.com/RexzeLu/zeekr_ha). Thanks to that project.

## License

MIT — see [LICENSE](LICENSE).
