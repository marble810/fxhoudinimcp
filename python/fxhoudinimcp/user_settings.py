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
MIN_PORT = 1024
MAX_PORT = 65535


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


def read_saved_port() -> int | None:
    """The port saved from Houdini's UI, or None when absent or invalid."""
    try:
        data = json.loads(user_settings_path().read_text(encoding="utf-8"))
        return validate_port(data.get("port")) if isinstance(data, dict) else None
    except (OSError, ValueError, TypeError):
        return None


def save_port(port: object) -> int:
    """Persist *port* for future Houdini and MCP client processes."""
    validated = validate_port(port)
    path = user_settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps({"port": validated}, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)
    return validated


def configured_port() -> int:
    """The base port for discovery: the UI-saved value, else DEFAULT_PORT."""
    return read_saved_port() or DEFAULT_PORT
