"""Application icon loading."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

ICONS_DIR = Path(__file__).parent.parent / "resources" / "icons"
LOGO_SVG = ICONS_DIR / "logo.svg"
# Bolder variant drawn for small sizes, where the full logo's detail blurs.
LOGO_SMALL_SVG = ICONS_DIR / "logo-small.svg"

SMALL_ICON_MAX = 32
ICON_SIZES = (16, 24, 32, 48, 64, 128, 256, 512)


def logo_svg_for_size(size: int) -> Path:
    """Return the logo SVG best suited to a pixel size."""
    if size <= SMALL_ICON_MAX and LOGO_SMALL_SVG.is_file():
        return LOGO_SMALL_SVG
    return LOGO_SVG


def render_logo(size: int) -> QPixmap:
    """Render the logo to a square pixmap of the given pixel size."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(str(logo_svg_for_size(size)))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pixmap


@lru_cache(maxsize=1)
def app_icon() -> QIcon:
    """Load the GitMgr application icon.

    Built from pixmaps so small sizes use the simplified logo; Qt's SVG
    icon engine keeps only one SVG per mode/state.
    """
    if not LOGO_SVG.is_file():
        return QIcon()
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addPixmap(render_logo(size))
    return icon


def apply_app_icon(app: QApplication | None = None) -> None:
    """Set the application and window icon from bundled resources."""
    target = app or QApplication.instance()
    if target is None:
        return
    icon = app_icon()
    if icon.isNull():
        return
    target.setWindowIcon(icon)
