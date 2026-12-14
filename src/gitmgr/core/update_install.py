"""Installing a verified update in place (no Qt).

GitMgr ships one release asset today: the PyInstaller bundle
``gitmgr-<version>-linux-<arch>.tar.gz``, which ``install.sh`` copies to
``~/.local/opt/gitmgr``. That copy is replaced in place: the verified tarball
is unpacked next to it, checked, and swapped in with two renames on the same
filesystem, keeping the old copy as ``.gitmgr.previous`` (rolled back if the
swap fails, deleted on the next start).

Copies that run from Python (a clone with ``scripts/install.sh``, pip, pipx,
and every macOS install, since there is no macOS asset) are not replaced:
the updater tells the user about the release and how to update instead.
"""

from __future__ import annotations

import os
import shutil
import stat
import sys
import tarfile
import tempfile
from dataclasses import dataclass
from enum import Enum
from pathlib import Path, PurePosixPath

EXECUTABLE_NAME = "gitmgr"
INTERNAL_DIR = "_internal"
# Bundle files install-portable.sh doesn't copy into the install dir.
_NOT_INSTALLED = ("install.sh", "README.md", "gitmgr.desktop", "icons")
MAX_UNPACKED = 3 * 1024 * 1024 * 1024
MAX_MEMBERS = 50_000


class InstallKind(Enum):
    PORTABLE_LINUX = "portable-linux"  # replace in place, then restart
    NOTIFY_ONLY = "notify-only"  # tell the user; they update it themselves


@dataclass(frozen=True)
class InstallInfo:
    kind: InstallKind
    install_dir: Path | None
    reason: str  # why NOTIFY_ONLY, for the dialog

    @property
    def can_install(self) -> bool:
        return self.kind is InstallKind.PORTABLE_LINUX


class InstallError(Exception):
    pass


def looks_like_bundle(directory: Path) -> bool:
    exe = directory / EXECUTABLE_NAME
    return (exe.is_file() and os.access(exe, os.X_OK)
            and (directory / INTERNAL_DIR).is_dir())


def detect_install(frozen: bool | None = None, executable: str | None = None,
                   platform: str | None = None) -> InstallInfo:
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    executable = sys.executable if executable is None else executable
    platform = sys.platform if platform is None else platform
    if not frozen:
        return InstallInfo(InstallKind.NOTIFY_ONLY, None,
                           "This copy of GitMgr runs from Python (a clone, pip or pipx), "
                           "so it can't replace itself. Update it with \"git pull\" and "
                           "\"./scripts/install.sh\" in your GitMgr clone.")
    if not platform.startswith("linux"):
        return InstallInfo(InstallKind.NOTIFY_ONLY, None,
                           "GitMgr releases don't include a build for this system yet, "
                           "so it can't update itself here.")
    install_dir = Path(executable).resolve().parent
    if not looks_like_bundle(install_dir):
        return InstallInfo(InstallKind.NOTIFY_ONLY, install_dir,
                           f"{install_dir} doesn't look like a GitMgr bundle, so the "
                           "updater won't replace it.")
    if not (os.access(install_dir, os.W_OK) and os.access(install_dir.parent, os.W_OK)):
        return InstallInfo(InstallKind.NOTIFY_ONLY, install_dir,
                           f"GitMgr is installed in {install_dir}, which you can't write "
                           "to, so it can't update itself. Download the release and run "
                           "its install.sh instead.")
    return InstallInfo(InstallKind.PORTABLE_LINUX, install_dir, "")


def bundle_top_dir(package_name: str) -> str:
    """"gitmgr-2.3.0-linux-x86_64.tar.gz" -> "gitmgr-2.3.0-linux-x86_64"."""
    if not package_name.endswith(".tar.gz"):
        raise InstallError(f"{package_name} is not a GitMgr bundle.")
    return package_name[: -len(".tar.gz")]


def previous_dir(install_dir: Path) -> Path:
    return install_dir.parent / f".{install_dir.name}.previous"


def _check_members(tar: tarfile.TarFile, top: str) -> None:
    total = 0
    members = tar.getmembers()
    if len(members) > MAX_MEMBERS:
        raise InstallError("The update has too many files.")
    for m in members:
        p = PurePosixPath(m.name)
        if p.is_absolute() or ".." in p.parts or not p.parts or p.parts[0] != top:
            raise InstallError(f"The update contains an unexpected path ({m.name[:120]}).")
        if not (m.isfile() or m.isdir() or m.issym()):
            raise InstallError(f"The update contains a special file ({m.name[:120]}).")
        if m.issym():
            target = PurePosixPath(m.linkname)
            resolved = (p.parent / target).parts
            if target.is_absolute() or _escapes(resolved, top):
                raise InstallError(f"The update contains a link that points outside it "
                                   f"({m.name[:120]}).")
        total += max(m.size, 0)
        if total > MAX_UNPACKED:
            raise InstallError("The update is too large to unpack.")


def _escapes(parts: tuple[str, ...], top: str) -> bool:
    stack: list[str] = []
    for part in parts:
        if part in ("", "."):
            continue
        if part == "..":
            if not stack:
                return True
            stack.pop()
        else:
            stack.append(part)
    return not stack or stack[0] != top


def unpack_bundle(package: Path, staging: Path, top: str) -> Path:
    """Unpack the verified tarball into ``staging``; return the bundle root."""
    try:
        with tarfile.open(package, "r:gz") as tar:
            _check_members(tar, top)
            if hasattr(tarfile, "data_filter"):
                tar.extractall(staging, filter="data")
            else:  # pragma: no cover - Python < 3.11.4
                tar.extractall(staging)
    except (tarfile.TarError, OSError, EOFError) as exc:
        raise InstallError(f"The update could not be unpacked ({exc}).") from exc
    root = staging / top
    if not looks_like_bundle(root):
        raise InstallError("The update doesn't contain a GitMgr bundle.")
    for name in _NOT_INSTALLED:
        p = root / name
        if p.is_dir() and not p.is_symlink():
            shutil.rmtree(p)
        elif p.exists() or p.is_symlink():
            p.unlink()
    exe = root / EXECUTABLE_NAME
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    return root


def install_portable_bundle(package: Path, install_dir: Path) -> Path:
    """Replace ``install_dir`` with the bundle in ``package`` (already verified).

    Returns the new executable. On any failure the old install is left (or
    put back) in place and InstallError says why.
    """
    if not looks_like_bundle(install_dir):
        raise InstallError(f"{install_dir} doesn't look like a GitMgr bundle.")
    top = bundle_top_dir(package.name)
    staging = Path(tempfile.mkdtemp(prefix=f".{install_dir.name}-update-",
                                    dir=install_dir.parent))
    try:
        root = unpack_bundle(package, staging, top)
        backup = previous_dir(install_dir)
        if backup.exists() or backup.is_symlink():
            _remove(backup)
        os.rename(install_dir, backup)
        _mark_swapping(install_dir)
        try:
            os.rename(root, install_dir)
        except OSError as exc:
            os.rename(backup, install_dir)
            _clear_swapping(install_dir)
            raise InstallError(f"The new version could not be put in place ({exc}). "
                               "The current version was kept.") from exc
    except OSError as exc:
        raise InstallError(f"The update could not be installed ({exc}).") from exc
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    _clear_swapping(install_dir)
    return install_dir / EXECUTABLE_NAME


def swapping_marker(install_dir: Path) -> Path:
    return install_dir.parent / f".{install_dir.name}.swapping"


def _mark_swapping(install_dir: Path) -> None:
    """Written between the two renames, so a crash there can be recognized."""
    try:
        swapping_marker(install_dir).write_text("")
    except OSError:
        pass


def _clear_swapping(install_dir: Path) -> None:
    try:
        swapping_marker(install_dir).unlink(missing_ok=True)
    except OSError:
        pass


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()


def recover_interrupted_swap(install_dir: Path) -> bool:
    """Put the old version back if GitMgr died between the two swap renames.

    Only when the swap marker is there and the install dir is missing (or is
    an empty directory something recreated): otherwise the backup is just
    the copy kept by a successful update, which belongs to the version that
    is running and must not replace it.
    """
    backup = previous_dir(install_dir)
    marker = swapping_marker(install_dir)
    if not marker.exists() or not looks_like_bundle(backup):
        return False
    try:
        if install_dir.is_dir() and not install_dir.is_symlink():
            if any(install_dir.iterdir()):
                _clear_swapping(install_dir)
                return False
            install_dir.rmdir()
        elif install_dir.exists() or install_dir.is_symlink():
            return False
        os.rename(backup, install_dir)
    except OSError:
        return False
    _clear_swapping(install_dir)
    return True


def cleanup_previous_install(install_dir: Path) -> bool:
    """Delete the copy an earlier update kept (called on startup)."""
    if recover_interrupted_swap(install_dir):
        return True
    backup = previous_dir(install_dir)
    if not (backup.exists() or backup.is_symlink()):
        return False
    try:
        _remove(backup)
    except OSError:
        return False
    return True


def restart_environment(env: dict[str, str]) -> dict[str, str]:
    """Environment for starting the new bundle from the running one.

    PyInstaller's bootloader marks its child processes and points
    LD_LIBRARY_PATH at the running bundle; the new copy has to start as a
    fresh top-level program instead. clean_env() (core/subprocess_env.py)
    undoes everything the bundle changed (LD_LIBRARY_PATH and the other
    *_ORIG variables, Qt/GLib/GTK paths inside the bundle, Qt platform and
    style overrides); PYINSTALLER_RESET_ENVIRONMENT=1 then makes the new
    bootloader treat itself as a top-level launch and rebuild its own.
    Always cleaned as frozen: only the frozen bundle restarts itself.
    """
    from gitmgr.core.subprocess_env import clean_env

    out = clean_env(env, frozen=True)
    out["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return out