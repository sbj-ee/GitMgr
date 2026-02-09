"""Shared constants for consistent styling across all views."""

from __future__ import annotations

from PySide6.QtGui import QFont

MONO_FONT_SIZE = 11
MONO_FONT_FAMILIES = ["Menlo", "Consolas", "DejaVu Sans Mono"]


def mono_font(size: int | None = None) -> QFont:
    """Create a standard monospace font.

    Args:
        size: Point size override. Defaults to MONO_FONT_SIZE (11).
    """
    font = QFont(MONO_FONT_FAMILIES[0], size or MONO_FONT_SIZE)
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setFamilies(MONO_FONT_FAMILIES)
    return font
