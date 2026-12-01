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
- **Live telemetry** (cloud polling): battery, range, odometer, cabin temp, charging figures,
  4× tyre pressure **and** temperature, 12 V battery, trips, service intervals, GPS location.
- **Closures**: 4 doors + 4 door locks, 4 windows (state **and** position), trunk + trunk lock,
  frunk, sunroof, central lock, charge-lid.
- **Remote control**: climate with target temp, rapid heat/cool, defrost, steering-wheel heat,
  seat heat ×4 / vent ×2, windows, sunshade, charging, charge limit, charge schedules, sentry,
  V2L, battery preconditioning, lock/unlock, flash, horn & flash.

## Entities

**110 entities** across 11 platforms. Names follow your Home Assistant language (`en`, `uk`
shipped), so you do not need to label cards by hand. Rows marked **◦** are *disabled by
default* — enable them under the device page if your car reports them.

### Sensors (46)

| Name | Key | Unit |  |
|---|---|---|---|
| 12V Battery | `battery_12v` | V |  |
| Battery Health | `battery_soh` | % | ◦ |
| Cabin Temperature | `cabin_temp` | °C |  |
| Charge Complete | `charge_complete_time` | — |  |
| Charging Current | `charge_current` | A |  |
| Charge Limit | `charge_limit` | % |  |
| Charging Power | `charge_power` | kW |  |
| Charging Speed | `charge_speed` | km/h |  |
| Charging Voltage | `charge_voltage` | V |  |
| Charger State | `charger_state` | — |  |
| Charging State | `charging_state` | — |  |
| Battery Temperature Level | `cold_battery` | — |  |
| Avg Consumption | `consumption` | kWh/100km |  |
| Days to Service | `days_to_service` | d |  |
| DC Station Current | `dc_pile_current` | A | ◦ |
| DC Station Voltage | `dc_pile_voltage` | V | ◦ |
| Distance to Service | `distance_to_service` | km |  |
| Gear | `gear` | — |  |
| Last Update | `last_update` | — |  |
| Odometer | `odometer` | km |  |
| Power Status | `power_status` | — |  |
| Range | `range` | km |  |
| Range at 100% | `range_100soc` | km | ◦ |
| Range to 20% | `range_20soc` | km | ◦ |
| Battery | `soc` | % |  |
| Speed | `speed` | km/h |  |
| Time to Full | `time_to_full` | min |  |
| Trip A | `trip_a` | km |  |
| Trip Since Parking | `trip_b` | km |  |
| Tyre Pressure FL | `tyre_fl` | kPa |  |
| Tyre Pressure FR | `tyre_fr` | kPa |  |
| Tyre Pressure RL | `tyre_rl` | kPa |  |
| Tyre Pressure RR | `tyre_rr` | kPa |  |
| Tyre Temperature FL | `tyre_t_fl` | °C |  |
| Tyre Temperature FR | `tyre_t_fr` | °C |  |
| Tyre Temperature RL | `tyre_t_rl` | °C |  |
| Tyre Temperature RR | `tyre_t_rr` | °C |  |
| Usage Mode | `usage_mode` | — |  |
| V2L Current | `v2l_current` | A | ◦ |
| V2L Power | `v2l_power` | W |  |
| V2L Time to Limit | `v2l_time_to_limit` | min | ◦ |
| V2L Voltage | `v2l_voltage` | V | ◦ |
| Window Position Front-Left | `window_pos_fl` | % | ◦ |
| Window Position Front-Right | `window_pos_fr` | % | ◦ |
| Window Position Rear-Left | `window_pos_rl` | % | ◦ |
| Window Position Rear-Right | `window_pos_rr` | % | ◦ |

### Binary sensors (29)

| Name | Key |
|---|---|
| Awake | `awake` |
| Battery Preconditioning | `battery_preheating` |
| Charge Cable | `charge_cable` |
| Charge Port Lid | `charge_port_lid` |
| Charging | `charging` |
| Door Front-Left | `door_fl` |
| Door Front-Right | `door_fr` |
| Door Lock Front-Left | `door_lock_fl` |
| Door Lock Front-Right | `door_lock_fr` |
| Door Lock Rear-Left | `door_lock_rl` |
| Door Lock Rear-Right | `door_lock_rr` |
| Door Rear-Left | `door_rl` |
| Door Rear-Right | `door_rr` |
| Frunk | `frunk` |
| High Beam | `high_beam` |
| Unlocked | `locked` |
| Low Beam | `low_beam` |
| Parking Brake | `parking_brake` |
| Plugged In | `plugged_in` |
| Scheduled Charging | `scheduled_charging` |
| Sunroof | `sunroof` |
| Trunk | `trunk` |
| Trunk Lock | `trunk_lock` |
| Tyre Warning | `tyre_warning` |
| V2L Delivering | `v2l_delivering` |
| Window Front-Left | `window_fl` |
| Window Front-Right | `window_fr` |
| Window Rear-Left | `window_rl` |
| Window Rear-Right | `window_rr` |

### Buttons (9)

| Name | Key |
|---|---|
| Flash Lights | `flash` |
| Horn & Flash | `honk_flash` |
| Parking Comfort Off | `parking_comfort_off` |
| Rapid Cool-Down | `rapid_cool` |
| Rapid Warm-Up | `rapid_warm` |
| Refresh | `refresh` |
| Unlock Driver Door | `unlock_driver` |
| Unlock Trunk | `unlock_trunk` |
| Windows Ventilation | `windows_vent` |

### Switches (8)

| Name | Key |
|---|---|
| Battery Preconditioning | `battery_preconditioning` |
| Charge Schedule 1 | `charge_schedule_1` |
| Charge Schedule 2 | `charge_schedule_2` |
| Charging | `charging_switch` |
| Defrost | `defrost` |
| Sentry Mode | `sentry` |
| Steering Wheel Heat | `steering_wheel_heat` |
| V2L | `v2l` |

### Selects (6)

| Name | Key |
|---|---|
| Seat Heat Front-Left | `seat_heat_fl` |
| Seat Heat Front-Right | `seat_heat_fr` |
| Seat Heat Rear-Left | `seat_heat_rl` |
| Seat Heat Rear-Right | `seat_heat_rr` |
| Seat Vent Front-Left | `seat_vent_fl` |
| Seat Vent Front-Right | `seat_vent_fr` |

### Numbers (2)

| Name | Key |
|---|---|
| Charge Limit | `charge_limit` |
| V2L Discharge Limit | `v2l_discharge_limit` |

### Time (4)

| Name | Key |
|---|---|
| Schedule 1 End | `schedule_1_end` |
| Schedule 1 Start | `schedule_1_start` |
| Schedule 2 End | `schedule_2_end` |
| Schedule 2 Start | `schedule_2_start` |

### Locks (2)

| Name | Key |
|---|---|
| Charge Lid | `charge_lid` |
| Doors | `doors` |

### Covers (2)

| Name | Key |
|---|---|
| Sunshade | `sunshade` |
| Windows | `windows` |

### Climate (1)

| Name | Key |
|---|---|
| Climate | `climate` |

### Device tracker (1)

| Name | Key |
|---|---|
| Location | `location` |

### Climate — ranges and modes

Target temperature **16–32 °C**, HVAC modes `off` / `heat_cool`. The `Rapid Warm-Up` and
`Rapid Cool-Down` buttons are presets on the same ZAF service.

### Select options

Seat heat (×4) and seat vent (×2) all take `off` / `low` / `medium` / `high`.

### Number ranges

`charge_limit` accepts **50–100 %**, `v2l_discharge_limit` **20–90 %**, step 1.

### Charge schedules

Two schedules: each has a switch (`charge_schedule_1/2`) plus start and end `time` entities.
Times are set and shown in **local time**.

### Events

Every command fires a `zeekr_7x_cn_command` event on the HA bus carrying the service id and the
verdict, so you can trigger automations off command success or failure.

### Status-less controls

Sentry, charge-lid, seat heat/vent and a few others have no read-back in the TSP status payload,
so they act **optimistically**: the entity reflects the command you sent, not a confirmed state.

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

---

## Українською

Повний перелік сутностей. Назви сутностей перекладені (`uk`, `en`) і беруться з мови
Home Assistant, тому їх не треба підписувати руками на картках. Переклади лежать у
`custom_components/zeekr_7x_cn/translations/`.

Усього **110 сутностей** на 11 платформах. Рядки з **◦** вимкнені за замовчуванням —
увімкніть їх на сторінці пристрою, якщо ваше авто їх віддає.

### Сенсори (46)

| Назва | Ключ | Од. |  |
|---|---|---|---|
| Акумулятор 12 В | `battery_12v` | V |  |
| Ресурс батареї | `battery_soh` | % | ◦ |
| Температура в салоні | `cabin_temp` | °C |  |
| Зарядиться о | `charge_complete_time` | — |  |
| Струм зарядки | `charge_current` | A |  |
| Ліміт заряду | `charge_limit` | % |  |
| Потужність зарядки | `charge_power` | kW |  |
| Швидкість зарядки | `charge_speed` | km/h |  |
| Напруга зарядки | `charge_voltage` | V |  |
| Код стану зарядки | `charger_state` | — |  |
| Стан зарядки | `charging_state` | — |  |
| Холодна батарея | `cold_battery` | — |  |
| Середня витрата | `consumption` | kWh/100km |  |
| До ТО, днів | `days_to_service` | d |  |
| Струм станції | `dc_pile_current` | A | ◦ |
| Напруга станції | `dc_pile_voltage` | V | ◦ |
| До ТО, км | `distance_to_service` | km |  |
| Передача | `gear` | — |  |
| Оновлено | `last_update` | — |  |
| Одометр | `odometer` | km |  |
| Стан живлення | `power_status` | — |  |
| Запас ходу | `range` | km |  |
| Запас ходу при 100 % | `range_100soc` | km | ◦ |
| Запас ходу до 20 % | `range_20soc` | km | ◦ |
| Заряд батареї | `soc` | % |  |
| Швидкість | `speed` | km/h |  |
| До кінця зарядки | `time_to_full` | min |  |
| Проміжна поїздка | `trip_a` | km |  |
| Після паркування | `trip_b` | km |  |
| Тиск шини ПЛ | `tyre_fl` | kPa |  |
| Тиск шини ПП | `tyre_fr` | kPa |  |
| Тиск шини ЗЛ | `tyre_rl` | kPa |  |
| Тиск шини ЗП | `tyre_rr` | kPa |  |
| Температура шини ПЛ | `tyre_t_fl` | °C |  |
| Температура шини ПП | `tyre_t_fr` | °C |  |
| Температура шини ЗЛ | `tyre_t_rl` | °C |  |
| Температура шини ЗП | `tyre_t_rr` | °C |  |
| Режим | `usage_mode` | — |  |
| Струм V2L | `v2l_current` | A | ◦ |
| Потужність V2L | `v2l_power` | W |  |
| V2L до ліміту | `v2l_time_to_limit` | min | ◦ |
| Напруга V2L | `v2l_voltage` | V | ◦ |
| Положення вікна ПЛ | `window_pos_fl` | % | ◦ |
| Положення вікна ПП | `window_pos_fr` | % | ◦ |
| Положення вікна ЗЛ | `window_pos_rl` | % | ◦ |
| Положення вікна ЗП | `window_pos_rr` | % | ◦ |

### Бінарні сенсори (29)

| Назва | Ключ |
|---|---|
| Авто не спить | `awake` |
| Підігрів АКБ | `battery_preheating` |
| Кабель зарядки | `charge_cable` |
| Лючок зарядки | `charge_port_lid` |
| Заряджається | `charging` |
| Двері ПЛ | `door_fl` |
| Двері ПП | `door_fr` |
| Замок дверей ПЛ | `door_lock_fl` |
| Замок дверей ПП | `door_lock_fr` |
| Замок дверей ЗЛ | `door_lock_rl` |
| Замок дверей ЗП | `door_lock_rr` |
| Двері ЗЛ | `door_rl` |
| Двері ЗП | `door_rr` |
| Передній багажник | `frunk` |
| Дальнє світло | `high_beam` |
| Відімкнено | `locked` |
| Ближнє світло | `low_beam` |
| Ручник | `parking_brake` |
| Кабель під'єднано | `plugged_in` |
| За розкладом | `scheduled_charging` |
| Люк | `sunroof` |
| Багажник | `trunk` |
| Замок багажника | `trunk_lock` |
| Попередження шин | `tyre_warning` |
| V2L віддає | `v2l_delivering` |
| Вікно ПЛ | `window_fl` |
| Вікно ПП | `window_fr` |
| Вікно ЗЛ | `window_rl` |
| Вікно ЗП | `window_rr` |

### Кнопки (9)

| Назва | Ключ |
|---|---|
| Моргнути фарами | `flash` |
| Сигнал і фари | `honk_flash` |
| Вимкнути комфорт | `parking_comfort_off` |
| Швидке охолодження | `rapid_cool` |
| Швидкий обігрів | `rapid_warm` |
| Оновити | `refresh` |
| Двері водія | `unlock_driver` |
| Відімкнути багажник | `unlock_trunk` |
| Провітрювання вікон | `windows_vent` |

### Перемикачі (8)

| Назва | Ключ |
|---|---|
| Підігрів АКБ | `battery_preconditioning` |
| Розклад 1 | `charge_schedule_1` |
| Розклад 2 | `charge_schedule_2` |
| Зарядка | `charging_switch` |
| Обдув скла | `defrost` |
| Вартовий режим | `sentry` |
| Підігрів керма | `steering_wheel_heat` |
| V2L | `v2l` |

### Списки (6)

| Назва | Ключ |
|---|---|
| Підігрів сидіння ПЛ | `seat_heat_fl` |
| Підігрів сидіння ПП | `seat_heat_fr` |
| Підігрів сидіння ЗЛ | `seat_heat_rl` |
| Підігрів сидіння ЗП | `seat_heat_rr` |
| Вентиляція ПЛ | `seat_vent_fl` |
| Вентиляція ПП | `seat_vent_fr` |

### Числа (2)

| Назва | Ключ |
|---|---|
| Ліміт заряду | `charge_limit` |
| Ліміт розряду V2L | `v2l_discharge_limit` |

### Час (4)

| Назва | Ключ |
|---|---|
| Розклад 1 — кінець | `schedule_1_end` |
| Розклад 1 — початок | `schedule_1_start` |
| Розклад 2 — кінець | `schedule_2_end` |
| Розклад 2 — початок | `schedule_2_start` |

### Замки (2)

| Назва | Ключ |
|---|---|
| Лючок зарядки | `charge_lid` |
| Двері | `doors` |

### Штори/вікна (2)

| Назва | Ключ |
|---|---|
| Шторка | `sunshade` |
| Вікна | `windows` |

### Клімат (1)

| Назва | Ключ |
|---|---|
| Клімат | `climate` |

### Трекер (1)

| Назва | Ключ |
|---|---|
| Розташування | `location` |

### Клімат — діапазони та режими

Цільова температура **16–32 °C**, режими `off` / `heat_cool`. Кнопки «Швидкий обігрів» та
«Швидке охолодження» — пресети того самого сервісу ZAF.

### Варіанти списків

Підігрів сидінь (×4) і вентиляція (×2): `off` / `low` / `medium` / `high`.

### Діапазони чисел

«Ліміт заряду» — **50–100 %**, «Ліміт розряду V2L» — **20–90 %**, крок 1.

### Розклади зарядки

Два розклади: перемикач (`charge_schedule_1/2`) плюс початок і кінець (`time`).
Час задається й показується **за місцевим часом**.

### Події

Кожна команда кидає подію `zeekr_7x_cn_command` на шину HA разом із id сервісу та вердиктом —
можна робити автоматизації на успіх чи помилку команди.

### Контроли без зворотного звʼязку

Вартовий режим, лючок зарядки, підігрів/вентиляція сидінь не мають читання стану у відповіді
TSP, тому працюють **оптимістично**: сутність показує надіслану команду, а не підтверджений стан.
