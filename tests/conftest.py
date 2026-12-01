"""Test bootstrap: import the component without a real Home Assistant install.

The tests here exercise pure protocol/plumbing logic (GW3 token lifecycle and
config-entry persistence), so Home Assistant is stubbed rather than installed.
If a real `homeassistant` is importable it is used as-is and nothing is stubbed.
"""
from __future__ import annotations

import json
import sys
import time
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
COMPONENT = REPO_ROOT / "custom_components" / "zeekr_7x_cn"


def _stub_homeassistant() -> None:
    """Register the handful of HA names the modules under test import."""
    try:  # a real install wins
        import homeassistant.helpers.update_coordinator  # noqa: F401
        return
    except ImportError:
        pass

    def mod(name, **attrs):
        m = types.ModuleType(name)
        m.__dict__.update(attrs)
        sys.modules[name] = m
        return m

    class _Platform(str):
        pass

    for name in ("SENSOR", "BINARY_SENSOR", "DEVICE_TRACKER", "CLIMATE", "LOCK",
                 "SWITCH", "COVER", "BUTTON", "SELECT"):
        setattr(_Platform, name, _Platform(name.lower()))

    class DataUpdateCoordinator:
        def __init__(self, hass, logger, name=None, update_interval=None):
            self.hass = hass
            self.logger = logger
            self.name = name
            self.update_interval = update_interval
            self.data = None

        def async_update_listeners(self):
            pass

        async def async_request_refresh(self):
            pass

    class UpdateFailed(Exception):
        pass

    from datetime import datetime, timezone

    mod("homeassistant")
    mod("homeassistant.config_entries", ConfigEntry=object)
    mod("homeassistant.util")
    from zoneinfo import ZoneInfo

    mod("homeassistant.util.dt", utcnow=lambda: datetime.now(timezone.utc),
        DEFAULT_TIME_ZONE=ZoneInfo("Europe/Kyiv"))
    mod("homeassistant.const", Platform=_Platform)
    mod("homeassistant.core", HomeAssistant=object)
    mod("homeassistant.helpers")
    mod("homeassistant.helpers.update_coordinator",
        DataUpdateCoordinator=DataUpdateCoordinator, UpdateFailed=UpdateFailed)


def _register_component_package() -> None:
    """Expose `zeekr_7x_cn.*` as a package WITHOUT running its __init__.

    The real __init__ pulls in HA platform machinery that these tests do not
    need; a synthetic parent module lets us import the submodules directly.
    """
    if "zeekr_7x_cn" in sys.modules:
        return
    pkg = types.ModuleType("zeekr_7x_cn")
    pkg.__path__ = [str(COMPONENT)]
    sys.modules["zeekr_7x_cn"] = pkg


_stub_homeassistant()
_register_component_package()


# --------------------------------------------------------------------------
# shared helpers
# --------------------------------------------------------------------------
@pytest.fixture
def jwt():
    """Build an unsigned JWT whose `exp` is `offset` seconds from now."""
    def _jwt(offset: float) -> str:
        def seg(obj):
            import base64
            return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")
        return f"{seg({'alg': 'RS256'})}.{seg({'exp': int(time.time() + offset)})}.sig"
    return _jwt


class Resp:
    """Stand-in for a requests.Response."""

    def __init__(self, payload, status: int = 200):
        self._payload = payload
        self.status_code = status
        self.text = json.dumps(payload)

    def json(self):
        return self._payload


class FakeSession:
    """Scripted requests.Session: pops one handler per call, records everything."""

    def __init__(self, script=None):
        self.script = list(script or [])
        self.calls: list[dict] = []

    def request(self, method, url, params=None, data=None, headers=None, timeout=None):
        self.calls.append({
            "method": method,
            "path": url.split(".com", 1)[1],
            "headers": headers,
            "body": json.loads(data) if data else None,
            "params": params,
        })
        assert self.script, f"unscripted request: {method} {url}"
        return self.script.pop(0)(self.calls[-1])


@pytest.fixture
def fake_session():
    return FakeSession


# --------------------------------------------------------------------------
# coordinator harness (shared by the coordinator and charge-limit tests)
# --------------------------------------------------------------------------
class FakeEntry:
    def __init__(self, data):
        self.data = data
        self.entry_id = "e1"


class FakeEntries:
    def __init__(self):
        self.updates: list[dict] = []

    def async_update_entry(self, entry, data=None):
        entry.data = data
        self.updates.append(data)


class FakeBus:
    def __init__(self):
        self.events: list[tuple[str, dict]] = []

    def async_fire(self, event_type, data=None):
        self.events.append((event_type, data or {}))


class FakeHass:
    def __init__(self):
        self.config_entries = FakeEntries()
        self.bus = FakeBus()
        self.tasks = []

    async def async_add_executor_job(self, fn, *args):
        return fn(*args)

    def async_create_task(self, coro):
        # keep it for the test to await deliberately instead of running it loose
        self.tasks.append(coro)
        return coro


@pytest.fixture
def build():
    """Make a ZeekrCoordinator wired to stub hass/entry objects."""
    from zeekr_7x_cn.coordinator import ZeekrCoordinator

    made = []

    def _build(data):
        hass, entry = FakeHass(), FakeEntry(data)
        made.append(hass)
        return hass, entry, ZeekrCoordinator(hass, entry)

    yield _build
    for hass in made:               # verdict tasks a test did not await
        for coro in hass.tasks:
            coro.close()


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Fail loudly on any real HTTP call.

    Without this a client method a test forgot to stub quietly reaches the live
    gateway: the test still passes, just seconds slower, and it depends on the
    network. Make that a visible failure instead.
    """
    import requests

    def blocked(self, method, url, *args, **kwargs):
        raise AssertionError(
            f"unstubbed network call: {method} {url} — stub the client method")

    monkeypatch.setattr(requests.sessions.Session, "request", blocked)


def stub_reads(coordinator, **overrides):
    """Stub every read `_poll` makes, so no test depends on the network."""
    defaults = {
        "vehicle_status": lambda vin: {},
        "charge_limit": lambda vin: None,
        "discharge_limit": lambda vin: None,
        "qrvs": lambda vin: {},
        "booking": lambda vin: {},
        "ensure_fresh": lambda *a, **k: None,
    }
    for name, fn in {**defaults, **overrides}.items():
        setattr(coordinator.client, name, fn)
    return coordinator
