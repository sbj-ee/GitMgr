"""Tests for application icon resources."""

from __future__ import annotations

from gitmgr.utils.icons import (
    LOGO_SMALL_SVG,
    LOGO_SVG,
    app_icon,
    logo_svg_for_size,
    render_logo,
)


def test_logo_file_exists():
    assert LOGO_SVG.is_file()


def test_small_logo_file_exists():
    assert LOGO_SMALL_SVG.is_file()


def test_app_icon_loads(qapp):
    icon = app_icon()
    assert not icon.isNull()


def test_small_sizes_use_simplified_logo():
    assert logo_svg_for_size(16) == LOGO_SMALL_SVG
    assert logo_svg_for_size(32) == LOGO_SMALL_SVG
    assert logo_svg_for_size(48) == LOGO_SVG
    assert logo_svg_for_size(256) == LOGO_SVG


def test_app_icon_has_small_and_large_pixmaps(qapp):
    sizes = {(s.width(), s.height()) for s in app_icon().availableSizes()}
    assert (16, 16) in sizes
    assert (256, 256) in sizes


def test_render_logo_is_opaque_in_center(qapp):
    image = render_logo(64).toImage()
    assert image.width() == 64
    # The tile fills the middle; the corners stay transparent.
    assert image.pixelColor(32, 32).alpha() == 255
    assert image.pixelColor(0, 0).alpha() == 0
