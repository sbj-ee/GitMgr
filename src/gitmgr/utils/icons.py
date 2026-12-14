"""Application icon loading."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QIconEngine, QPainter, QPalette, QPixmap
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


# ── Themed UI icons ──────────────────────────────────────────────────

UI_ICONS_DIR = ICONS_DIR / "ui"


class _TintedSvgIconEngine(QIconEngine):
    """Icon engine that draws a ``currentColor`` SVG in the palette's
    text color at paint time.

    Because the color is read from the application palette whenever the
    icon is drawn, icons follow theme switches without any refresh
    plumbing, and disabled/selected states get the matching colors.
    """

    def __init__(self, svg_text: str):
        super().__init__()
        self._svg = svg_text
        self._renderers: dict[int, QSvgRenderer] = {}
        self._pixmaps: dict[tuple, QPixmap] = {}

    def _color(self, mode: QIcon.Mode):
        pal = QApplication.palette()
        if mode == QIcon.Mode.Disabled:
            return pal.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText)
        if mode == QIcon.Mode.Selected:
            return pal.color(QPalette.ColorGroup.Active, QPalette.ColorRole.HighlightedText)
        return pal.color(QPalette.ColorGroup.Active, QPalette.ColorRole.ButtonText)

    def _renderer(self, mode: QIcon.Mode) -> QSvgRenderer:
        color = self._color(mode)
        key = color.rgba()
        renderer = self._renderers.get(key)
        if renderer is None:
            data = self._svg.replace("currentColor", color.name())
            renderer = QSvgRenderer(QByteArray(data.encode("utf-8")))
            self._renderers[key] = renderer
        return renderer

    def paint(self, painter, rect, mode, state):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._renderer(mode).render(painter, QRectF(rect))
        painter.restore()

    def pixmap(self, size, mode, state):
        return self.scaledPixmap(size, mode, state, 1.0)

    def scaledPixmap(self, size, mode, state, scale):
        w = max(1, round(size.width() * scale))
        h = max(1, round(size.height() * scale))
        key = (w, h, self._color(mode).rgba())
        cached = self._pixmaps.get(key)
        if cached is not None:
            return cached
        pm = QPixmap(w, h)
        pm.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._renderer(mode).render(painter, QRectF(0, 0, w, h))
        painter.end()
        pm.setDevicePixelRatio(scale)
        self._pixmaps[key] = pm
        return pm

    def clone(self):
        engine = _TintedSvgIconEngine(self._svg)
        _ENGINES.append(engine)
        return engine

    def key(self):
        return "gitmgr-tinted-svg"


# QIcon takes ownership of its engine in C++; keep Python references so
# PySide never collects an engine that a live QIcon still uses.
_ENGINES: list[_TintedSvgIconEngine] = []


@lru_cache(maxsize=None)
def ui_icon(name: str) -> QIcon:
    """Return a theme-following icon from resources/icons/ui/<name>.svg.

    Returns a null QIcon if the file does not exist.
    """
    path = UI_ICONS_DIR / f"{name}.svg"
    if not path.is_file():
        return QIcon()
    engine = _TintedSvgIconEngine(path.read_text(encoding="utf-8"))
    _ENGINES.append(engine)
    return QIcon(engine)
