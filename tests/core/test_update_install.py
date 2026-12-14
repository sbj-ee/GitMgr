"""Installing a verified Linux bundle in place (temporary directories only)."""

from __future__ import annotations

import os
import shutil
import tarfile

import pytest

from gitmgr.core import update_install as ui
from tests.update_helpers import make_bundle, make_installed_bundle


@pytest.fixture
def install_dir(tmp_path):
    return make_installed_bundle(tmp_path / "opt" / "gitmgr")


# ── detect_install ──


def test_python_installs_are_notify_only():
    info = ui.detect_install(frozen=False, executable="/usr/bin/python3", platform="linux")
    assert info.kind is ui.InstallKind.NOTIFY_ONLY and not info.can_install
    assert "git pull" in info.reason


def test_frozen_macos_is_notify_only(install_dir):
    info = ui.detect_install(frozen=True, executable=str(install_dir / "gitmgr"),
                             platform="darwin")
    assert not info.can_install


def test_frozen_linux_bundle_can_install(install_dir):
    info = ui.detect_install(frozen=True, executable=str(install_dir / "gitmgr"),
                             platform="linux")
    assert info.can_install and info.install_dir == install_dir.resolve()


def test_frozen_linux_symlinked_launcher_resolves(install_dir, tmp_path):
    link = tmp_path / "bin" / "gitmgr"
    link.parent.mkdir()
    link.symlink_to(install_dir / "gitmgr")
    info = ui.detect_install(frozen=True, executable=str(link), platform="linux")
    assert info.install_dir == install_dir.resolve()


def test_not_a_bundle_is_notify_only(tmp_path):
    exe = tmp_path / "bin" / "gitmgr"
    exe.parent.mkdir()
    exe.write_text("x")
    exe.chmod(0o755)
    info = ui.detect_install(frozen=True, executable=str(exe), platform="linux")
    assert not info.can_install and "doesn't look like" in info.reason


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write anywhere")
def test_read_only_install_is_notify_only(install_dir):
    install_dir.parent.chmod(0o555)
    try:
        info = ui.detect_install(frozen=True, executable=str(install_dir / "gitmgr"),
                                 platform="linux")
    finally:
        install_dir.parent.chmod(0o755)
    assert not info.can_install and "can't write" in info.reason


# ── install_portable_bundle ──


def test_install_replaces_bundle_and_keeps_previous(install_dir, tmp_path):
    pkg = make_bundle(tmp_path, marker="new")
    exe = ui.install_portable_bundle(pkg, install_dir)
    assert exe == install_dir / "gitmgr"
    assert "new" in exe.read_text() and os.access(exe, os.X_OK)
    assert (install_dir / "_internal" / "base_library.zip").read_text() == "new"
    assert (install_dir / "gitmgr.svg").exists()
    # Like install-portable.sh: the installer files stay out of the install dir.
    for name in ("install.sh", "README.md", "gitmgr.desktop", "icons"):
        assert not (install_dir / name).exists(), name
    prev = ui.previous_dir(install_dir)
    assert "old" in (prev / "gitmgr").read_text()
    # No staging directories left behind.
    assert sorted(p.name for p in install_dir.parent.iterdir()) == [".gitmgr.previous",
                                                                    "gitmgr"]
    assert ui.cleanup_previous_install(install_dir)
    assert not prev.exists()
    assert not ui.cleanup_previous_install(install_dir)


def test_second_update_replaces_old_previous(install_dir, tmp_path):
    ui.install_portable_bundle(make_bundle(tmp_path, marker="one"), install_dir)
    (tmp_path / "b").mkdir()
    ui.install_portable_bundle(make_bundle(tmp_path / "b", marker="two"), install_dir)
    assert "two" in (install_dir / "gitmgr").read_text()
    assert "one" in (ui.previous_dir(install_dir) / "gitmgr").read_text()


def test_swap_failure_rolls_back(install_dir, tmp_path, monkeypatch):
    pkg = make_bundle(tmp_path)
    real_rename = os.rename
    calls = []

    def flaky(src, dst):
        calls.append((str(src), str(dst)))
        if len(calls) == 2:
            raise OSError("disk full")
        return real_rename(src, dst)

    monkeypatch.setattr(ui.os, "rename", flaky)
    with pytest.raises(ui.InstallError, match="current version was kept"):
        ui.install_portable_bundle(pkg, install_dir)
    assert "old" in (install_dir / "gitmgr").read_text()
    assert sorted(p.name for p in install_dir.parent.iterdir()) == ["gitmgr"]


def _evil(tmp_path, member, data=b"x"):
    return make_bundle(tmp_path, extra_members=[(member, data)])


def _sym(name, target):
    info = tarfile.TarInfo(name)
    info.type = tarfile.SYMTYPE
    info.linkname = target
    return info


@pytest.mark.parametrize("member", [
    "gitmgr-9.9.9-linux-x86_64/../escape.txt",
    "/tmp/abs.txt",
    "other-top/file.txt",
])
def test_unexpected_paths_rejected(install_dir, tmp_path, member):
    with pytest.raises(ui.InstallError, match="unexpected path"):
        ui.install_portable_bundle(_evil(tmp_path, member), install_dir)
    assert "old" in (install_dir / "gitmgr").read_text()
    assert not (tmp_path / "escape.txt").exists()


@pytest.mark.parametrize("target", ["/etc/passwd", "../../outside", "../../../x"])
def test_symlinks_out_of_bundle_rejected(install_dir, tmp_path, target):
    pkg = make_bundle(tmp_path, extra_members=[
        (_sym("gitmgr-9.9.9-linux-x86_64/_internal/link", target), None)])
    with pytest.raises(ui.InstallError, match="points outside"):
        ui.install_portable_bundle(pkg, install_dir)


def test_symlink_inside_bundle_allowed(install_dir, tmp_path):
    pkg = make_bundle(tmp_path, extra_members=[
        (_sym("gitmgr-9.9.9-linux-x86_64/_internal/lib.so", "base_library.zip"), None)])
    ui.install_portable_bundle(pkg, install_dir)
    assert (install_dir / "_internal" / "lib.so").is_symlink()


def test_device_files_rejected(install_dir, tmp_path):
    info = tarfile.TarInfo("gitmgr-9.9.9-linux-x86_64/dev")
    info.type = tarfile.CHRTYPE
    pkg = make_bundle(tmp_path, extra_members=[(info, None)])
    with pytest.raises(ui.InstallError, match="special file"):
        ui.install_portable_bundle(pkg, install_dir)


def test_bundle_without_executable_rejected(install_dir, tmp_path):
    pkg = tmp_path / "gitmgr-9.9.9-linux-x86_64.tar.gz"
    with tarfile.open(pkg, "w:gz") as tar:
        info = tarfile.TarInfo("gitmgr-9.9.9-linux-x86_64/readme")
        tar.addfile(info)
    with pytest.raises(ui.InstallError, match="doesn't contain a GitMgr bundle"):
        ui.install_portable_bundle(pkg, install_dir)
    assert "old" in (install_dir / "gitmgr").read_text()


def test_corrupt_tarball_rejected(install_dir, tmp_path):
    pkg = tmp_path / "gitmgr-9.9.9-linux-x86_64.tar.gz"
    pkg.write_bytes(b"not a tarball")
    with pytest.raises(ui.InstallError, match="could not be unpacked"):
        ui.install_portable_bundle(pkg, install_dir)


def test_refuses_to_replace_non_bundle(tmp_path):
    target = tmp_path / "home"
    target.mkdir()
    with pytest.raises(ui.InstallError, match="doesn't look like"):
        ui.install_portable_bundle(make_bundle(tmp_path), target)


def test_bundle_top_dir():
    assert ui.bundle_top_dir("gitmgr-2.3.0-linux-x86_64.tar.gz") == "gitmgr-2.3.0-linux-x86_64"
    with pytest.raises(ui.InstallError):
        ui.bundle_top_dir("gitmgr.zip")


def test_restart_environment_resets_pyinstaller_state(monkeypatch):
    from gitmgr.core import subprocess_env

    monkeypatch.setattr(subprocess_env, "_bundle_dirs", lambda: ["/opt/gitmgr"])
    env = ui.restart_environment({"LD_LIBRARY_PATH": "/opt/gitmgr/_internal",
                                  "LD_LIBRARY_PATH_ORIG": "/usr/local/lib", "HOME": "/h"})
    assert env == {"LD_LIBRARY_PATH": "/usr/local/lib", "HOME": "/h",
                   "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    env = ui.restart_environment({"LD_LIBRARY_PATH": "/opt/gitmgr/_internal"})
    assert "LD_LIBRARY_PATH" not in env


def test_restart_environment_drops_bundle_variables(monkeypatch):
    from gitmgr.core import subprocess_env

    monkeypatch.setattr(subprocess_env, "_bundle_dirs", lambda: ["/opt/gitmgr"])
    env = ui.restart_environment({
        "LD_LIBRARY_PATH": "/opt/gitmgr/_internal:/usr/lib",
        "LD_LIBRARY_PATH_ORIG": "/usr/lib",
        "QT_PLUGIN_PATH": "/opt/gitmgr/_internal/PySide6/Qt/plugins",
        "QT_QPA_PLATFORM": "offscreen",
        "HOME": "/h",
    })
    assert env["LD_LIBRARY_PATH"] == "/usr/lib"
    assert "LD_LIBRARY_PATH_ORIG" not in env
    assert "QT_PLUGIN_PATH" not in env
    assert "QT_QPA_PLATFORM" not in env
    assert env["HOME"] == "/h"
    assert env["PYINSTALLER_RESET_ENVIRONMENT"] == "1"


def test_interrupted_swap_is_recovered_on_startup(install_dir):
    # Simulate a crash between the two renames.
    backup = ui.previous_dir(install_dir)
    os.rename(install_dir, backup)
    ui.swapping_marker(install_dir).write_text("")
    assert not install_dir.exists()
    assert ui.cleanup_previous_install(install_dir)
    assert "old" in (install_dir / "gitmgr").read_text()
    assert not backup.exists()
    assert not ui.swapping_marker(install_dir).exists()


def test_interrupted_swap_with_recreated_empty_dir(install_dir):
    backup = ui.previous_dir(install_dir)
    os.rename(install_dir, backup)
    ui.swapping_marker(install_dir).write_text("")
    install_dir.mkdir()
    assert ui.recover_interrupted_swap(install_dir)
    assert "old" in (install_dir / "gitmgr").read_text()


def test_kept_previous_copy_never_replaces_a_missing_install(install_dir, tmp_path):
    # After a successful update the backup is the *older* version; if the
    # user later removes the install, it must not be resurrected.
    ui.install_portable_bundle(make_bundle(tmp_path, marker="new"), install_dir)
    shutil.rmtree(install_dir)
    assert not ui.recover_interrupted_swap(install_dir)
    assert not install_dir.exists()


def test_successful_install_leaves_no_swap_marker(install_dir, tmp_path):
    ui.install_portable_bundle(make_bundle(tmp_path), install_dir)
    assert not ui.swapping_marker(install_dir).exists()
    assert not ui.recover_interrupted_swap(install_dir)
    assert "new" in (install_dir / "gitmgr").read_text()
