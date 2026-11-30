"""User-managed port setting shared by the plugin and the MCP client.

The setting lives in the user's application-config directory rather than in
Houdini's package file, so the Houdini UI can change it without asking anyone
to edit JSON by hand. This module deliberately imports no ``hou``: startup and
its tests use it in headless Python too.
"""

from __future__ import annotations

# Built-in
import json
import os
import platform
from pathlib import Path

# High enough to avoid the common low-port collisions that motivated moving
# away from 8100, while staying below the ephemeral range used by Linux
# (32768+) and Windows/macOS (49152+).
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


def configured_port(env_var: str | None = None) -> int:
    """The base port to use, before the next-free-port search.

    A value saved from the Houdini UI wins because it is the most recent
    deliberate user choice. Otherwise *env_var* is honoured when given, then
    DEFAULT_PORT.
    """
    saved = read_saved_port()
    if saved is not None:
        return saved
    if env_var:
        try:
            return validate_port(os.environ.get(env_var, ""))
        except ValueError:
            pass
    return DEFAULT_PORT
