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


def _serving(*ports):
    async def find(host, base, max_tries=16, timeout=1.0):
        return [{"port": p, "pid": p * 10} for p in ports if base <= p < base + max_tries]

    return find


@pytest.mark.asyncio
async def test_sessions_mark_the_current_one(bridge, monkeypatch):
    b, _ = bridge
    monkeypatch.setattr(session, "find_servers", _serving(28100, 28101))
    found = await session.list_sessions(b)
    assert [(s["port"], s["current"]) for s in found] == [(28100, True), (28101, False)]


@pytest.mark.asyncio
async def test_connect_refuses_a_port_nothing_serves_and_names_what_does(bridge, monkeypatch):
    b, ctx = bridge
    monkeypatch.setattr(session, "find_servers", _serving(28100))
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
    monkeypatch.setattr(session, "find_servers", _serving(28100))
    result = await session.stop_houdini(ctx)
    process.terminate.assert_called_once()
    b.retarget.assert_awaited_once_with(28100)
    assert result == {"stopped": 281010, "port": 28101, "reconnected_to": 28100}


@pytest.mark.asyncio
async def test_sessions_scan_from_the_ui_saved_port(bridge, monkeypatch):
    from fxhoudinimcp import user_settings

    seen = []

    async def find(host, base, max_tries=16, timeout=1.0):
        seen.append(base)
        return []

    user_settings.save_port(29222)
    monkeypatch.setattr(session, "find_servers", find)

    assert await session.list_sessions(bridge[0]) == []
    assert seen == [29222]


def test_headless_script_loads_the_plugin_and_the_scene():
    script = session._hython_script("C:/shots/a.hip")
    compile(script, "<hython>", "exec")
    assert "hou.hipFile.load('C:/shots/a.hip'" in script
    assert "startup.start(background=False)" in script
