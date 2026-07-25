"""Tests for application icon resources."""

from __future__ import annotations

from gitmgr.utils.icons import LOGO_SVG, app_icon


def test_logo_file_exists():
    assert LOGO_SVG.is_file()


def test_app_icon_loads():
    icon = app_icon()
    assert not icon.isNull()
