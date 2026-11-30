"""Tests for the UI-managed port setting the client reads."""

from __future__ import annotations

# Third-party
import pytest

# Internal
from fxhoudinimcp import user_settings
from fxhoudinimcp.bridge import HoudiniBridge


def test_default_is_the_new_high_port():
    assert user_settings.DEFAULT_PORT == 28100
    assert user_settings.configured_port() == 28100


def test_saved_port_is_read_back_and_used_by_the_bridge():
    user_settings.save_port(29222)

    assert user_settings.read_saved_port() == 29222
    assert user_settings.configured_port() == 29222
    assert HoudiniBridge().port == 29222


def test_previous_scan_base_is_kept_across_a_port_change():
    user_settings.save_port(29222, previous_port=28100)

    assert user_settings.read_previous_ports() == (28100,)
    assert user_settings.scan_bases() == (29222, 28100)


def test_previous_scan_bases_survive_saving_an_unchanged_port():
    user_settings.save_port(29222, previous_port=28100)
    user_settings.save_port(29222, previous_port=29222)

    assert user_settings.read_previous_ports() == (28100,)
    assert user_settings.scan_bases() == (29222, 28100)


def test_repeated_port_changes_keep_the_recent_scan_bases():
    user_settings.save_port(29222, previous_port=28100)
    user_settings.save_port(29333, previous_port=29222)

    assert user_settings.scan_bases() == (29333, 29222, 28100)


def test_invalid_saved_port_is_ignored():
    user_settings.user_settings_path().parent.mkdir(parents=True, exist_ok=True)
    user_settings.user_settings_path().write_text('{"port": 8100.5}', encoding="utf-8")

    assert user_settings.read_saved_port() is None
    assert user_settings.configured_port() == user_settings.DEFAULT_PORT


@pytest.mark.parametrize("port", [0, 1023, 65536, "not-a-port", True])
def test_invalid_ports_are_refused(port):
    with pytest.raises(ValueError):
        user_settings.save_port(port)
