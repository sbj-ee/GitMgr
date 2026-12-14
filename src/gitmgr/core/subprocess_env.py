"""Launch external programs from a frozen (PyInstaller) build safely.

A PyInstaller bundle changes its own environment so the bundled libraries
load: the bootloader prepends <_internal> to LD_LIBRARY_PATH (saving the
previous value in LD_LIBRARY_PATH_ORIG), the Qt runtime hooks set
QT_PLUGIN_PATH/QML2_IMPORT_PATH, and other hooks set GLib/GDK/GTK paths.
Child processes inherit all of that, so a system program such as Meld
loads the bundle's libraries and fails (for example "Meld requires
Gtk+ 3.20 or higher").

Every launch of an external program should go through run(), popen() or
call(), which pass clean_env() to the child. When GitMgr is not frozen
the environment is passed through unchanged.
"""

from __future__ import annotations

import os
import subprocess
import sys
from typing import Mapping

from loguru import logger

# Library search paths: the bootloader saves the original under <VAR>_ORIG.
_LIBRARY_VARS = ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH", "DYLD_FRAMEWORK_PATH")

# Variables that PyInstaller runtime hooks (Qt, GLib, GDK pixbuf, GTK,
# Tcl/Tk) or common packagers set to paths inside the bundle. They are
# dropped for children when they point into the bundle.
_BUNDLE_VARS = (
    "QT_PLUGIN_PATH",
    "QT_QPA_PLATFORM_PLUGIN_PATH",
    "QML_IMPORT_PATH",
    "QML2_IMPORT_PATH",
    "QT_QPA_FONTDIR",
    "GIO_EXTRA_MODULES",
    "GSETTINGS_SCHEMA_DIR",
    "GDK_PIXBUF_MODULE_FILE",
    "GDK_PIXBUF_MODULEDIR",
    "GI_TYPELIB_PATH",
    "GTK_PATH",
    "GTK_DATA_PREFIX",
    "GTK_EXE_PREFIX",
    "GTK_IM_MODULE_FILE",
    "PANGO_LIBDIR",
    "PANGO_SYSCONFDIR",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "TCL_LIBRARY",
    "TK_LIBRARY",
    "TCLLIBPATH",
)

# Variables that select how Qt draws. GitMgr itself (or the smoke test) may
# set them; a child GUI program should pick its own platform and style.
_QT_CHILD_VARS = ("QT_QPA_PLATFORM", "QT_STYLE_OVERRIDE")


def is_frozen() -> bool:
    """True when running from a PyInstaller (or similar) bundle."""
    return bool(getattr(sys, "frozen", False)) or hasattr(sys, "_MEIPASS")


def _bundle_dirs() -> list[str]:
    dirs = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        dirs.append(os.path.realpath(meipass))
    if getattr(sys, "executable", None):
        dirs.append(os.path.realpath(os.path.dirname(sys.executable)))
    return dirs


def _inside_bundle(value: str, bundle_dirs: list[str]) -> bool:
    for part in value.split(os.pathsep):
        if not part:
            continue
        real = os.path.realpath(part)
        for base in bundle_dirs:
            if real == base or real.startswith(base.rstrip(os.sep) + os.sep):
                return True
    return False


def clean_env(
    env: Mapping[str, str] | None = None, *, frozen: bool | None = None
) -> dict[str, str]:
    """Return the environment an external program should run with.

    Args:
        env: Base environment (defaults to os.environ). Callers that add
            variables (e.g. GIT_AUTHOR_*) pass their own copy.
        frozen: Override the frozen check (for tests).

    Not frozen: a copy of *env*, unchanged. Frozen: restore every variable
    that has a <VAR>_ORIG twin, drop bundle entries from library paths
    that have no saved original, drop Qt/GLib/GTK variables that point into
    the bundle, drop Qt platform/style overrides, and drop the *_ORIG
    bookkeeping variables.
    """
    source = dict(os.environ if env is None else env)
    if frozen is None:
        frozen = is_frozen()
    if not frozen:
        return source

    result = dict(source)
    bundle_dirs = _bundle_dirs()

    # 1. Anything the launcher saved as <VAR>_ORIG goes back to that value.
    for key in [k for k in source if k.endswith("_ORIG") and len(k) > 5]:
        name = key[: -len("_ORIG")]
        original = source[key]
        if original:
            result[name] = original
        else:
            result.pop(name, None)
        result.pop(key, None)

    # 2. Library paths with no saved original: remove bundle entries; drop
    #    the variable if nothing else is left.
    for name in _LIBRARY_VARS:
        if f"{name}_ORIG" in source or name not in result:
            continue
        kept = [
            p for p in result[name].split(os.pathsep)
            if p and not _inside_bundle(p, bundle_dirs)
        ]
        if kept:
            result[name] = os.pathsep.join(kept)
        else:
            result.pop(name, None)

    # 3. Qt / GLib / GTK / certificate variables: drop when they point into
    #    the bundle (a value the user set outside it is kept).
    for name in _BUNDLE_VARS:
        if f"{name}_ORIG" in source or name not in result:
            continue
        if not bundle_dirs or _inside_bundle(result[name], bundle_dirs):
            result.pop(name, None)

    # 4. Qt platform/style overrides must not leak into child programs.
    for name in _QT_CHILD_VARS:
        if f"{name}_ORIG" not in source:
            result.pop(name, None)

    return result


def _with_env(kwargs: dict) -> dict:
    kwargs = dict(kwargs)
    kwargs["env"] = clean_env(kwargs.get("env"))
    return kwargs


def run(args, **kwargs) -> subprocess.CompletedProcess:
    """subprocess.run with a cleaned environment."""
    return subprocess.run(args, **_with_env(kwargs))


def popen(args, **kwargs) -> subprocess.Popen:
    """subprocess.Popen with a cleaned environment."""
    return subprocess.Popen(args, **_with_env(kwargs))


def call(args, **kwargs) -> int:
    """subprocess.call with a cleaned environment."""
    return subprocess.call(args, **_with_env(kwargs))


def open_url(url: str) -> bool:
    """Open url in the desktop's browser/handler with a cleaned environment.

    Uses xdg-open (Linux) or open (macOS) so the handler does not inherit
    the bundle's library path; falls back to Qt if that fails.
    """
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    try:
        popen([opener, url], start_new_session=True,
              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError as exc:
        logger.warning("{} failed for {}: {}; falling back to Qt", opener, url, exc)
    try:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        return bool(QDesktopServices.openUrl(QUrl(url)))
    except Exception as exc:  # pragma: no cover - Qt unavailable
        logger.error("Could not open {}: {}", url, exc)
        return False
