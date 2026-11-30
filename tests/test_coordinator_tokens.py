"""Coordinator side of the token lifecycle: seeding and config-entry persistence."""
from __future__ import annotations

import asyncio

import pytest

from homeassistant.helpers.update_coordinator import UpdateFailed

from zeekr_cn import const
from zeekr_cn.coordinator import ZeekrCoordinator, ZeekrTSPError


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


class FakeHass:
    def __init__(self):
        self.config_entries = FakeEntries()

    async def async_add_executor_job(self, fn, *args):
        return fn(*args)

    def async_create_task(self, coro):
        coro.close()


@pytest.fixture
def build():
    def _build(data):
        hass, entry = FakeHass(), FakeEntry(data)
        return hass, entry, ZeekrCoordinator(hass, entry)
    return _build


SMS_ENTRY = {const.CONF_JWT: "jwt1", const.CONF_UTDID: "u1",
             const.CONF_TSP_ACCESS_TOKEN: "acc1", const.CONF_TSP_REFRESH_TOKEN: "ref1"}
GRIC_ENTRY = {const.CONF_AUTH_METHOD: const.AUTH_GRIC,
              const.CONF_GRIC_REFRESH_TOKEN: "g-r", const.CONF_GRIC_ACCESS_TOKEN: "g-a",
              const.CONF_VEHICLE_IDENTIFIER: "vid", const.CONF_UTDID: "d"}


class TestSeeding:
    def test_tsp_client_gets_the_stored_pair(self, build):
        _, _, c = build(dict(SMS_ENTRY))
        assert c.is_gric is False
        assert c.client.gw3_access == "acc1"
        assert c.client.gw3_refresh == "ref1"

    def test_missing_tokens_are_empty_not_none(self, build):
        _, _, c = build({const.CONF_JWT: "j", const.CONF_UTDID: "u"})
        assert c.client.gw3_access == ""
        assert c.client.gw3_refresh == ""


class TestPersistence:
    def test_rotated_tsp_pair_is_written_back(self, build):
        hass, entry, c = build(dict(SMS_ENTRY))
        c.client.gw3_access, c.client.gw3_refresh = "acc2", "ref2"
        c._persist_tokens()
        assert entry.data[const.CONF_TSP_ACCESS_TOKEN] == "acc2"
        assert entry.data[const.CONF_TSP_REFRESH_TOKEN] == "ref2"
        # the rest of the entry survives
        assert entry.data[const.CONF_JWT] == "jwt1"
        assert entry.data[const.CONF_UTDID] == "u1"

    def test_unchanged_tokens_do_not_rewrite_the_entry(self, build):
        hass, _, c = build(dict(SMS_ENTRY))
        c._persist_tokens()
        assert hass.config_entries.updates == []

    def test_persisted_even_when_the_poll_fails(self, build, monkeypatch):
        """A refresh rotates the pair; if the next call then fails, the old
        refresh token is already dead and must not be what we keep."""
        hass, entry, c = build(dict(SMS_ENTRY))

        def boom():
            c.client.gw3_access, c.client.gw3_refresh = "a-new", "r-new"
            raise ZeekrTSPError("500", "status blew up")

        monkeypatch.setattr(c, "_poll", boom)
        with pytest.raises(UpdateFailed):
            asyncio.run(c._async_update_data())
        assert entry.data[const.CONF_TSP_REFRESH_TOKEN] == "r-new"

    def test_gric_entry_persists_gric_keys_only(self, build):
        _, entry, c = build(dict(GRIC_ENTRY))
        assert c.is_gric is True
        c.client.refresh_token, c.client.access_token = "g-r2", "g-a2"
        c._persist_tokens()
        assert entry.data[const.CONF_GRIC_REFRESH_TOKEN] == "g-r2"
        assert entry.data[const.CONF_GRIC_ACCESS_TOKEN] == "g-a2"
        assert const.CONF_TSP_REFRESH_TOKEN not in entry.data


class TestPoll:
    def test_ensure_fresh_runs_on_the_tsp_path(self, build, monkeypatch):
        _, _, c = build({const.CONF_JWT: "j", const.CONF_UTDID: "u"})
        calls = []
        monkeypatch.setattr(c.client, "ensure_fresh", lambda *a, **k: calls.append("fresh"))
        monkeypatch.setattr(c.client, "login", lambda: None)
        monkeypatch.setattr(c.client, "vehicle_list", lambda: [])
        c._poll()
        assert calls == ["fresh"]

    def test_gric_path_is_untouched(self, build, monkeypatch):
        _, _, c = build(dict(GRIC_ENTRY))
        monkeypatch.setattr(c.client, "login", lambda: None)
        monkeypatch.setattr(c.client, "vehicle_list", lambda: [])
        assert not hasattr(c.client, "ensure_fresh")
        assert c._poll() == {}
