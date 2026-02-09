"""Tests for theme color helpers."""

from unittest.mock import patch

from PySide6.QtGui import QColor

from gitmgr.utils.theme import (
    _DARK_COLORS,
    _LIGHT_COLORS,
    get_theme_colors,
    is_dark_theme,
)


def test_light_colors_has_required_keys():
    """Light palette has all required color keys."""
    required = [
        "graph_node_fill", "diff_add_bg", "diff_add_fg", "diff_del_bg",
        "diff_del_fg", "diff_add_word", "diff_del_word", "diff_context_fg",
        "diff_blank_bg", "diff_hunk_fg", "diff_divider",
        "hl_add_fg", "hl_add_bg", "hl_del_fg", "hl_del_bg", "hl_hunk_fg",
        "blame_bg_1", "blame_bg_2", "blame_bg_3",
        "blame_bg_4", "blame_bg_5", "blame_bg_6",
        "danger_fg",
    ]
    for key in required:
        assert key in _LIGHT_COLORS, f"Missing key in light colors: {key}"
        assert isinstance(_LIGHT_COLORS[key], QColor)


def test_dark_colors_has_required_keys():
    """Dark palette has all required color keys."""
    for key in _LIGHT_COLORS:
        assert key in _DARK_COLORS, f"Missing key in dark colors: {key}"
        assert isinstance(_DARK_COLORS[key], QColor)


def test_get_theme_colors_returns_light_by_default():
    """Default theme should return light colors."""
    with patch("gitmgr.utils.theme.current_theme", return_value="light"):
        colors = get_theme_colors()
        assert colors is _LIGHT_COLORS


def test_get_theme_colors_returns_dark():
    """Dark theme returns dark colors."""
    with patch("gitmgr.utils.theme.current_theme", return_value="dark"):
        colors = get_theme_colors()
        assert colors is _DARK_COLORS


def test_is_dark_theme():
    """is_dark_theme reflects current theme."""
    with patch("gitmgr.utils.theme.current_theme", return_value="dark"):
        assert is_dark_theme() is True
    with patch("gitmgr.utils.theme.current_theme", return_value="light"):
        assert is_dark_theme() is False


def test_dark_and_light_have_different_diff_colors():
    """Dark and light diff colors should differ."""
    assert _LIGHT_COLORS["diff_add_bg"].name() != _DARK_COLORS["diff_add_bg"].name()
    assert _LIGHT_COLORS["diff_del_bg"].name() != _DARK_COLORS["diff_del_bg"].name()
