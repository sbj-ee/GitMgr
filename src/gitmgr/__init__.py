"""GitMgr - A cross-platform Git repository manager."""

from __future__ import annotations

import subprocess
from pathlib import Path

_UNKNOWN_VERSION = "0.0.0+unknown"


def _version_from_checkout() -> str | None:
    """``git describe`` output when running from GitMgr's own checkout.

    Only trusted when this package sits at <repo>/src/gitmgr of a GitMgr
    checkout. An installed copy can live inside some *other* repository
    (e.g. a project's .venv), where ``git describe`` would report that
    project's version.
    """
    pkg_dir = Path(__file__).resolve().parent
    src_dir = pkg_dir.parent
    root = src_dir.parent
    if src_dir.name != "src" or not (root / ".git").exists():
        return None
    try:
        pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
    except OSError:
        return None
    if 'name = "gitmgr"' not in pyproject:
        return None
    try:
        from gitmgr.core import subprocess_env

        result = subprocess_env.run(
            ["git", "describe", "--tags", "--always"],
            capture_output=True, text=True, timeout=5, cwd=root,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    out = result.stdout.strip()
    if result.returncode != 0 or not out:
        return None
    return out[1:] if out.startswith("v") else out


def _version_from_build() -> str | None:
    """Version written by setuptools-scm at install/build time."""
    try:
        from gitmgr._version import version  # type: ignore[import-not-found]
    except ImportError:
        return None
    return version or None


def _version_from_metadata() -> str | None:
    """Version from the installed distribution's metadata."""
    try:
        from importlib.metadata import PackageNotFoundError, version
    except ImportError:  # pragma: no cover - stdlib on 3.8+
        return None
    try:
        return version("gitmgr")
    except PackageNotFoundError:
        return None


def _get_version() -> str:
    """Resolve the app version: live checkout, then build file, then metadata."""
    for source in (_version_from_checkout, _version_from_build, _version_from_metadata):
        found = source()
        if found and found != "0.0.0":
            return found
    return _UNKNOWN_VERSION


__version__ = _get_version()
