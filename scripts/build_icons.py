"""Generate platform icon files from the logo SVGs.

Writes, under packaging/icons/:
  gitmgr.ico          Windows (PNG-compressed entries, 16-256 px)
  gitmgr.icns         macOS (PNG-compressed entries, 16-1024 px)
  png/gitmgr-<N>.png  Individual sizes, e.g. for Linux hicolor themes

Sizes up to 32 px are drawn from logo-small.svg, larger ones from logo.svg
(see gitmgr.utils.icons). Needs only PySide6:

    python scripts/build_icons.py
"""

from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "packaging" / "icons"

ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
# (OSType, pixel size) -- PNG payloads are accepted for all of these.
ICNS_TYPES = (
    (b"icp4", 16),
    (b"icp5", 32),
    (b"ic11", 32),    # 16@2x
    (b"icp6", 64),
    (b"ic12", 64),    # 32@2x
    (b"ic07", 128),
    (b"ic08", 256),
    (b"ic13", 256),   # 128@2x
    (b"ic09", 512),
    (b"ic14", 512),   # 256@2x
    (b"ic10", 1024),  # 512@2x
)
PNG_SIZES = (16, 24, 32, 48, 64, 128, 256, 512, 1024)


def _png_bytes(size: int) -> bytes:
    from PySide6.QtCore import QBuffer, QIODevice

    from gitmgr.utils.icons import render_logo

    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    if not render_logo(size).save(buf, "PNG"):
        raise RuntimeError(f"Failed to render {size}px icon")
    return bytes(buf.data())


def build_ico(pngs: dict[int, bytes]) -> bytes:
    """Pack PNG images into a .ico container."""
    header = struct.pack("<HHH", 0, 1, len(ICO_SIZES))
    offset = 6 + 16 * len(ICO_SIZES)
    entries, blobs = b"", b""
    for size in ICO_SIZES:
        data = pngs[size]
        dim = 0 if size >= 256 else size  # 0 means 256 in ICO headers
        entries += struct.pack(
            "<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset,
        )
        blobs += data
        offset += len(data)
    return header + entries + blobs


def build_icns(pngs: dict[int, bytes]) -> bytes:
    """Pack PNG images into a .icns container."""
    body = b"".join(
        ostype + struct.pack(">I", 8 + len(pngs[size])) + pngs[size]
        for ostype, size in ICNS_TYPES
    )
    return b"icns" + struct.pack(">I", 8 + len(body)) + body


def main() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, str(ROOT / "src"))
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication.instance() or QGuiApplication(sys.argv)  # noqa: F841

    sizes = sorted(set(ICO_SIZES) | {s for _, s in ICNS_TYPES} | set(PNG_SIZES))
    pngs = {size: _png_bytes(size) for size in sizes}

    png_dir = OUT_DIR / "png"
    png_dir.mkdir(parents=True, exist_ok=True)
    for size in PNG_SIZES:
        (png_dir / f"gitmgr-{size}.png").write_bytes(pngs[size])
    (OUT_DIR / "gitmgr.ico").write_bytes(build_ico(pngs))
    (OUT_DIR / "gitmgr.icns").write_bytes(build_icns(pngs))

    for path in sorted(OUT_DIR.rglob("*")):
        if path.is_file():
            print(path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
