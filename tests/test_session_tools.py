"""Choosing, starting and stopping the Houdini this server talks to."""

from __future__ import annotations

# Built-in
from unittest.mock import AsyncMock, MagicMock

# Third-party
import pytest

# Internal
from fxhoudinimcp.tools import session


@pytest.fixture
def bridge(monkeypatch):
    bridge = MagicMock(host="localhost", port=28100)
    bridge.retarget = AsyncMock()
    ctx = MagicMock()
    monkeypatch.setattr(session, "_get_bridge", lambda _ctx: bridge)
    monkeypatch.setattr(session, "_started", {})
    return bridge, ctx


def _patch_serving(monkeypatch, *ports):
    async def find(host, base, max_tries=16, timeout=1.0):
        return [{"port": p, "pid": p * 10} for p in ports if base <= p < base + max_tries]

    async def find_for_bases(host, bases, max_tries=16, timeout=1.0):
        return [
            {"port": p, "pid": p * 10}
            for base in bases
            for p in ports
            if base <= p < base + max_tries
        ]

    monkeypatch.setattr(session, "find_servers", find)
    monkeypatch.setattr(session, "find_servers_for_bases", find_for_bases)


@pytest.mark.asyncio
async def test_sessions_mark_the_current_one(bridge, monkeypatch):
    b, _ = bridge
    _patch_serving(monkeypatch, 28100, 28101)
    found = await session.list_sessions(b)
    assert [(s["port"], s["current"]) for s in found] == [(28100, True), (28101, False)]


@pytest.mark.asyncio
async def test_connect_refuses_a_port_nothing_serves_and_names_what_does(bridge, monkeypatch):
    b, ctx = bridge
    _patch_serving(monkeypatch, 28100)
    with pytest.raises(ValueError, match=r"No Houdini answers on port 28105\. Serving: 28100"):
        await session.connect_houdini(ctx, 28105)
    b.retarget.assert_not_called()


@pytest.mark.asyncio
async def test_stop_refuses_a_session_it_did_not_start(bridge):
    _, ctx = bridge
    with pytest.raises(ValueError, match="not started by this server"):
        await session.stop_houdini(ctx, pid=1234)


@pytest.mark.asyncio
async def test_stop_goes_back_to_the_previous_session(bridge, monkeypatch):
    b, ctx = bridge
    b.port = 28101
    process = MagicMock(pid=281010)
    session._started[281010] = (process, 28101, 28100)
    _patch_serving(monkeypatch, 28100)
    result = await session.stop_houdini(ctx)
    process.terminate.assert_called_once()
    b.retarget.assert_awaited_once_with(28100)
    assert result == {"stopped": 281010, "port": 28101, "reconnected_to": 28100}


@pytest.mark.asyncio
async def test_sessions_scan_from_the_ui_saved_port(bridge, monkeypatch):
    from fxhoudinimcp import user_settings

    seen = []

    async def find_for_bases(host, bases, max_tries=16, timeout=1.0):
        seen.append(bases)
        return []

    user_settings.save_port(29222)
    monkeypatch.setattr(session, "find_servers_for_bases", find_for_bases)

    assert await session.list_sessions(bridge[0]) == []
    assert seen == [(29222,)]


@pytest.mark.asyncio
async def test_sessions_stay_visible_in_the_range_a_port_change_replaced(bridge, monkeypatch):
    from fxhoudinimcp import user_settings

    user_settings.save_port(29222, previous_port=28100)
    _patch_serving(monkeypatch, 28100, 29222)

    found = await session.list_sessions(bridge[0])

    assert [s["port"] for s in found] == [29222, 28100]


@pytest.mark.asyncio
async def test_start_keeps_the_scan_bases_it_used_before_launch(bridge, monkeypatch, tmp_path):
    from fxhoudinimcp import user_settings

    calls = []

    async def find_for_bases(host, bases, max_tries=16, timeout=1.0):
        calls.append(bases)
        if len(calls) == 1:
            user_settings.save_port(29222, previous_port=28100)
            return []
        return [{"port": 28100, "pid": 999}]

    process = MagicMock(pid=999)
    process.poll.return_value = None
    user_settings.save_port(28100)
    monkeypatch.setattr(session, "find_hython", lambda: tmp_path / "hython")
    monkeypatch.setattr(session.subprocess, "Popen", MagicMock(return_value=process))
    monkeypatch.setattr(session, "find_servers_for_bases", find_for_bases)

    result = await session.start_houdini(bridge[1], wait_seconds=5)

    assert result["pid"] == 999
    assert calls == [(28100,), (28100,)]


def test_headless_script_loads_the_plugin_and_the_scene():
    script = session._hython_script("C:/shots/a.hip")
    compile(script, "<hython>", "exec")
    assert "hou.hipFile.load('C:/shots/a.hip'" in script
    assert "startup.start(background=False)" in script
