"""User-managed port setting shared by the plugin and the MCP client.

The Houdini UI writes this file, and the client reads it to choose the base of
its port scan. It is deliberately independent of the Houdini package file, so
changing the port never means editing JSON by hand.
"""

from __future__ import annotations

# Built-in
import json
import os
import platform
from pathlib import Path

# Keep in sync with houdini/scripts/python/fxhoudinimcp_server/settings.py.
# High enough to avoid common low-port collisions, while staying below the
# ephemeral range used by Linux (32768+) and Windows/macOS (49152+).
DEFAULT_PORT = 28100
LEGACY_DEFAULT_PORT = 8100
MIN_PORT = 1024
MAX_PORT = 65535
MAX_PREVIOUS_SCAN_BASES = 4


def user_settings_path() -> Path:
    """The JSON file holding preferences written from Houdini's UI."""
    system = platform.system()
    if system == "Windows":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif system == "Darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "fxhoudinimcp" / "settings.json"


def validate_port(value: object) -> int:
    """Return *value* as a valid unprivileged TCP port, or raise ValueError."""
    if isinstance(value, bool):
        raise ValueError("port must be an integer")
    if isinstance(value, int):
        port = value
    elif isinstance(value, str) and value.strip().isdigit():
        port = int(value.strip())
    else:
        raise ValueError("port must be an integer")
    if not MIN_PORT <= port <= MAX_PORT:
        raise ValueError(f"port must be between {MIN_PORT} and {MAX_PORT}")
    return port


def _read_settings() -> dict:
    try:
        data = json.loads(user_settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _valid_saved_value(data: dict, key: str) -> int | None:
    try:
        return validate_port(data.get(key))
    except ValueError:
        return None


def read_saved_port() -> int | None:
    """The port saved from Houdini's UI, or None when absent or invalid."""
    return _valid_saved_value(_read_settings(), "port")


def read_previous_ports() -> tuple[int, ...]:
    """Scan bases the UI-saved port replaced, in most-recent-first order."""
    data = _read_settings()
    values = data.get("previous_ports")
    if not isinstance(values, list):
        values = [data.get("previous_port")]
    ports: list[int] = []
    for value in values:
        try:
            port = validate_port(value)
        except ValueError:
            continue
        if port not in ports:
            ports.append(port)
    return tuple(ports[:MAX_PREVIOUS_SCAN_BASES])


def save_port(port: object, previous_port: object | None = None) -> int:
    """Persist *port* for future Houdini and MCP client processes.

    *previous_port* keeps the ranges live sessions already use visible while
    Houdini is still serving there; restart moves them to the new base.
    """
    validated = validate_port(port)
    data = {"port": validated}
    previous: list[int] = []
    if previous_port is not None:
        candidate = validate_port(previous_port)
        if candidate != validated:
            previous.append(candidate)
    for port_value in read_previous_ports():
        if port_value != validated and port_value not in previous:
            previous.append(port_value)
    if previous:
        data["previous_ports"] = previous[:MAX_PREVIOUS_SCAN_BASES]
    path = user_settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)
    return validated


def configured_port() -> int:
    """The base port for discovery: the UI-saved value, else DEFAULT_PORT."""
    return read_saved_port() or DEFAULT_PORT


def scan_bases() -> tuple[int, ...]:
    """Base ports to scan, newest first, including bases UI changes replaced."""
    bases = [configured_port()]
    for previous in read_previous_ports():
        if previous not in bases:
            bases.append(previous)
    return tuple(bases)
