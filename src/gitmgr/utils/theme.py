"""Theme management for light/dark mode switching."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from loguru import logger

THEMES_DIR = Path(__file__).parent.parent / "resources" / "themes"
SETTING_KEY = "appearance/theme"
DEFAULT_THEME = "light"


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

    stylesheet = qss_path.read_text()
    app.setStyleSheet(stylesheet)

    # Persist the choice
    settings = QSettings()
    settings.setValue(SETTING_KEY, name)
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
