
## Full entity set (v0.3.0)
Built from the verified GW3 `ZAF`/`RHL`/`RWS`/`RDL`/`RDU`/`RDC`/`RDO`/`RCS`/`RSM`/`PCM` services.

**Sensors:** battery %, range, odometer, time-to-full, avg consumption, speed, cabin temp,
exterior temp, charger state, power status, 4× tyre pressure.
**Binary sensors:** charging, plugged-in, 4× door, trunk, frunk, 4× window, sunroof.
**Device tracker:** GPS location.
**Climate:** cabin A/C (HVAC off/heat-cool + target temp; serviceId ZAF `AC`).
**Locks:** central doors (RDL/RDU), charge-lid (RDC/RDO).
**Switches:** defrost (ZAF `DF`), steering-wheel heat (ZAF `SW`), sentry (RSM), charging (RCS).
**Covers:** windows (RWS `window`), sunshade (RWS `sunshade`).
**Selects:** seat heat ×4 + seat vent ×2, levels off/low/medium/high (ZAF `SH.*`/`SV.*`).
**Buttons:** flash lights, horn & flash, parking-comfort-off, refresh (RHL/PCM).

**Verified live on the car:** read of full status; climate 22°C/5min (preClimateActive→true);
steering-wheel heat (steerWhlHeatingSts 2→1). Other commands use the identical, proven GW3
`remote_control` path. Status-less controls (sentry, charge-lid, seats) act optimistically.
