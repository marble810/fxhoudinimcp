"""The lifespan must not hold up the MCP handshake (issue #129)."""

from __future__ import annotations

# Built-in
import asyncio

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
    monkeypatch.setattr(server, "find_servers", slow_scan)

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
    monkeypatch.setattr(server, "find_servers", no_scan)

    async def enter():
        async with server.lifespan(None) as state:
            return state["bridge"].port

    assert await enter() == 29222
