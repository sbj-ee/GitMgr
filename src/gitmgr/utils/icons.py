"""Application icon loading."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

ICONS_DIR = Path(__file__).parent.parent / "resources" / "icons"
LOGO_SVG = ICONS_DIR / "logo.svg"


@lru_cache(maxsize=1)
def app_icon() -> QIcon:
    """Load the GitMgr application icon."""
    if LOGO_SVG.is_file():
        return QIcon(str(LOGO_SVG))
    return QIcon()


def apply_app_icon(app: QApplication | None = None) -> None:
    """Set the application and window icon from bundled resources."""
    target = app or QApplication.instance()
    if target is None:
        return
    icon = app_icon()
    if icon.isNull():
        return
    target.setWindowIcon(icon)
