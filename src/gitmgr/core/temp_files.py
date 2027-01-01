"""Temporary files handed to external tools, removed when GitMgr exits."""

from __future__ import annotations

import atexit
import os
import shutil
import tempfile

_paths: set[str] = set()


def make_temp_dir(prefix: str) -> str:
    """Create a private temp folder that is deleted on exit."""
    path = tempfile.mkdtemp(prefix=prefix)
    _paths.add(path)
    return path


def remove_on_exit(path: str) -> None:
    """Delete *path* when GitMgr exits, if it is still there."""
    _paths.add(path)


def discard(path: str) -> None:
    """Delete *path* now."""
    _paths.discard(path)
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
        return
    try:
        os.unlink(path)
    except OSError:
        pass


@atexit.register
def cleanup() -> None:
    """Delete everything still registered."""
    for path in list(_paths):
        discard(path)
