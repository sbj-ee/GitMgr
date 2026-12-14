"""Theme management for light/dark mode switching."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication
from loguru import logger

THEMES_DIR = Path(__file__).parent.parent / "resources" / "themes"
SETTING_KEY = "appearance/theme"
DEFAULT_THEME = "light"

# ── Theme-aware color palettes ────────────────────────────────────────

_LIGHT_COLORS = {
    # Graph delegate
    "graph_node_fill": QColor("#ffffff"),
    # Diff viewer
    "diff_add_bg": QColor("#e6ffec"),
    "diff_add_fg": QColor("#24292e"),
    "diff_del_bg": QColor("#ffebe9"),
    "diff_del_fg": QColor("#24292e"),
    "diff_add_word": QColor("#a0f0a0"),
    "diff_del_word": QColor("#ffc0c0"),
    "diff_context_fg": QColor("#6a737d"),
    "diff_blank_bg": QColor("#f6f8fa"),
    "diff_hunk_fg": QColor("#0366d6"),
    "diff_divider": QColor("#d0d7de"),
    # Diff highlighter
    "hl_add_fg": QColor("#22863a"),
    "hl_add_bg": QColor("#f0fff4"),
    "hl_del_fg": QColor("#cb2431"),
    "hl_del_bg": QColor("#ffeef0"),
    "hl_hunk_fg": QColor("#0366d6"),
    # Blame view
    "blame_bg_1": QColor(255, 255, 230),
    "blame_bg_2": QColor(230, 255, 230),
    "blame_bg_3": QColor(230, 240, 255),
    "blame_bg_4": QColor(255, 230, 255),
    "blame_bg_5": QColor(255, 240, 230),
    "blame_bg_6": QColor(240, 230, 255),
    # Discard button accent
    "danger_fg": QColor("#d73a49"),
    "success_fg": QColor("#28a745"),
    "warning_fg": QColor("#d29922"),
}

_DARK_COLORS = {
    # Graph delegate
    "graph_node_fill": QColor("#1e1e1e"),
    # Diff viewer
    "diff_add_bg": QColor("#1a3a2a"),
    "diff_add_fg": QColor("#d4d4d4"),
    "diff_del_bg": QColor("#3a1a1a"),
    "diff_del_fg": QColor("#d4d4d4"),
    "diff_add_word": QColor("#2e6e3e"),
    "diff_del_word": QColor("#6e2e2e"),
    "diff_context_fg": QColor("#808080"),
    "diff_blank_bg": QColor("#252526"),
    "diff_hunk_fg": QColor("#569cd6"),
    "diff_divider": QColor("#3c3c3c"),
    # Diff highlighter
    "hl_add_fg": QColor("#4ec959"),
    "hl_add_bg": QColor("#1a3a2a"),
    "hl_del_fg": QColor("#f14c4c"),
    "hl_del_bg": QColor("#3a1a1a"),
    "hl_hunk_fg": QColor("#569cd6"),
    # Blame view
    "blame_bg_1": QColor(60, 58, 40),
    "blame_bg_2": QColor(40, 60, 40),
    "blame_bg_3": QColor(40, 48, 60),
    "blame_bg_4": QColor(60, 40, 60),
    "blame_bg_5": QColor(60, 48, 40),
    "blame_bg_6": QColor(48, 40, 60),
    # Discard button accent
    "danger_fg": QColor("#f14c4c"),
    "success_fg": QColor("#4ec959"),
    "warning_fg": QColor("#e3b341"),
}


def is_dark_theme() -> bool:
    """Check if the current theme is dark."""
    return current_theme() == "dark"


def get_theme_colors() -> dict[str, QColor]:
    """Get the color palette for the current theme.

    Returns a dict of named QColor values appropriate for the active theme.
    """
    return _DARK_COLORS if is_dark_theme() else _LIGHT_COLORS


def build_palette(name: str) -> QPalette:
    """Build a QPalette matching a theme.

    The QSS files only style widgets they name. Plain container widgets
    (scroll-area contents, stacked pages, etc.) fall back to the palette,
    so the palette must agree with the stylesheet or those areas render
    in the platform's default light colors under the dark theme.
    """
    if name != "dark":
        return QApplication.style().standardPalette()

    pal = QPalette()
    window = QColor("#1e1e1e")
    base = QColor("#1e1e1e")
    alt_base = QColor("#252526")
    text = QColor("#cccccc")
    disabled = QColor("#5a5a5a")
    button = QColor("#3c3c3c")
    highlight = QColor("#094771")

    role = QPalette.ColorRole
    pal.setColor(role.Window, window)
    pal.setColor(role.WindowText, text)
    pal.setColor(role.Base, base)
    pal.setColor(role.AlternateBase, alt_base)
    pal.setColor(role.Text, text)
    pal.setColor(role.Button, button)
    pal.setColor(role.ButtonText, text)
    pal.setColor(role.BrightText, QColor("#ffffff"))
    pal.setColor(role.ToolTipBase, alt_base)
    pal.setColor(role.ToolTipText, text)
    pal.setColor(role.PlaceholderText, QColor("#808080"))
    pal.setColor(role.Highlight, highlight)
    pal.setColor(role.HighlightedText, QColor("#ffffff"))
    pal.setColor(role.Link, QColor("#569cd6"))
    pal.setColor(role.Light, QColor("#505050"))
    pal.setColor(role.Midlight, QColor("#454545"))
    pal.setColor(role.Mid, QColor("#3c3c3c"))
    pal.setColor(role.Dark, QColor("#181818"))
    pal.setColor(role.Shadow, QColor("#000000"))

    group = QPalette.ColorGroup.Disabled
    for r in (role.WindowText, role.Text, role.ButtonText):
        pal.setColor(group, r, disabled)
    return pal


def available_themes() -> list[str]:
    """Return list of available theme names."""
    themes = []
    for qss in sorted(THEMES_DIR.glob("*.qss")):
        themes.append(qss.stem)
    return themes


def current_theme() -> str:
    """Get the currently configured theme name."""
    settings = QSettings()
    return settings.value(SETTING_KEY, DEFAULT_THEME)


def apply_theme(name: str) -> None:
    """Apply a theme to the application.

    Args:
        name: Theme name (e.g. "light" or "dark").
    """
    qss_path = THEMES_DIR / f"{name}.qss"
    if not qss_path.exists():
        logger.warning("Theme file not found: {}", qss_path)
        return

    app = QApplication.instance()
    if app is None:
        return

    # Persist the choice first: widgets that restyle themselves on the
    # palette change below query current_theme()/is_dark_theme().
    settings = QSettings()
    settings.setValue(SETTING_KEY, name)

    stylesheet = qss_path.read_text()
    app.setPalette(build_palette(name))
    app.setStyleSheet(stylesheet)
    logger.info("Applied theme: {}", name)


def toggle_theme() -> str:
    """Toggle between light and dark theme.

    Returns:
        Name of the newly applied theme.
    """
    cur = current_theme()
    new_theme = "dark" if cur == "light" else "light"
    apply_theme(new_theme)
    return new_theme
