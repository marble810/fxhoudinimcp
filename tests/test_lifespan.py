"""The lifespan must not hold up the MCP handshake (issue #129)."""

from __future__ import annotations

# Built-in
import asyncio
from unittest.mock import AsyncMock, MagicMock

# Third-party
import pytest

# Internal
from fxhoudinimcp import server


@pytest.mark.asyncio
async def test_lifespan_yields_before_discovery_finishes(monkeypatch):
    # The SDK answers `initialize` only after the lifespan yields, so a slow
    # port scan here is a slow handshake, and Cline drops servers after 3 s.
    async def slow_scan(*args, **kwargs):
        await asyncio.sleep(30)
        return []

    monkeypatch.delenv("HOUDINI_PORT", raising=False)
    monkeypatch.setattr(server, "find_servers_for_bases", slow_scan)

    async def enter():
        async with server.lifespan(None) as state:
            return state["bridge"].port

    assert await asyncio.wait_for(enter(), timeout=1) == 28100


@pytest.mark.asyncio
async def test_lifespan_uses_the_ui_saved_port(monkeypatch):
    from fxhoudinimcp import user_settings

    async def no_scan(*args, **kwargs):
        return []

    user_settings.save_port(29222)
    monkeypatch.delenv("HOUDINI_PORT", raising=False)
    monkeypatch.setattr(server, "find_servers_for_bases", no_scan)

    async def enter():
        async with server.lifespan(None) as state:
            return state["bridge"].port

    assert await enter() == 29222


@pytest.mark.asyncio
async def test_discovery_scans_the_range_a_port_change_replaced(monkeypatch):
    from fxhoudinimcp import user_settings

    seen = []

    async def scan(host, bases, **kwargs):
        seen.append(bases)
        return []

    user_settings.save_port(29222, previous_port=28100)
    monkeypatch.setattr(server, "find_servers_for_bases", scan)
    bridge = MagicMock(host="localhost", port=29222)
    bridge.health_check = AsyncMock(side_effect=RuntimeError("nothing serving"))

    await server._discover(bridge, pinned=False)

    assert seen == [(29222, 28100)]
