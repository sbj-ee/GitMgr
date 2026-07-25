"""Shared constants for consistent styling across all views."""

from __future__ import annotations

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QLayout

from gitmgr.constants import UI_FONT_SIZE, UI_PANEL_MARGIN, UI_PANEL_SPACING

MONO_FONT_SIZE = UI_FONT_SIZE
MONO_FONT_FAMILIES = ["Menlo", "Consolas", "DejaVu Sans Mono"]


def mono_font(size: int | None = None) -> QFont:
    """Create a standard monospace font.

    Args:
        size: Point size override. Defaults to MONO_FONT_SIZE.
    """
    font = QFont(MONO_FONT_FAMILIES[0], size or MONO_FONT_SIZE)
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setFamilies(MONO_FONT_FAMILIES)
    return font


def apply_compact_layout(layout: QLayout) -> None:
    """Apply standard compact panel margins and spacing."""
    layout.setContentsMargins(
        UI_PANEL_MARGIN,
        UI_PANEL_MARGIN,
        UI_PANEL_MARGIN,
        UI_PANEL_MARGIN,
    )
    layout.setSpacing(UI_PANEL_SPACING)
