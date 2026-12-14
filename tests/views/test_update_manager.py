"""Help ▸ Check for Updates, offscreen: check, dialog, skip, install, restart."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from PySide6.QtWidgets import QMessageBox

from gitmgr.core import update_fetch as uf
from gitmgr.core.update_install import InstallInfo, InstallKind
from gitmgr.core.update_signing_key import set_update_signing_public_key_for_tests
from gitmgr.views import update_manager as um
from tests.core.test_update_fetch import FakeTransport
from tests.update_helpers import (
    MinisignTestSigner,
    make_bundle,
    make_installed_bundle,
    release_json,
    sha256sums,
)

PKG = "gitmgr-9.9.9-linux-x86_64.tar.gz"


class FakeSettings:
    def __init__(self):
        self.check_updates_automatically = True
        self.update_last_check = ""
        self.update_skipped_version = ""


NOTIFY = InstallInfo(InstallKind.NOTIFY_ONLY, None, "Update it with git pull.")


def _manager(transport, version="2.2.1", install=NOTIFY, settings=None):
    m = um.UpdateManager(settings=settings or FakeSettings(),
                         transports_factory=lambda: [transport],
                         install_info=install, version=version)
    m.infos = []
    m._info = lambda parent, title, text: m.infos.append(text)
    return m


def _wait_checked(qtbot, m):
    qtbot.waitUntil(lambda: not m.checking, timeout=5000)


def test_manual_check_up_to_date(qtbot):
    m = _manager(FakeTransport({}, release=release_json(tag="v2.2.1")))
    m.check(None, manual=True)
    _wait_checked(qtbot, m)
    assert m.dialog is None
    assert m.infos == ["You're up to date. GitMgr 2.2.1 is the latest version."]


def test_manual_check_dev_build_on_latest_tag(qtbot):
    m = _manager(FakeTransport({}, release=release_json(tag="v2.2.1")),
                 version="2.2.1-4-gabc1234")
    m.check(None, manual=True)
    _wait_checked(qtbot, m)
    assert "development build (2.2.1-4-gabc1234) is based on it" in m.infos[0]


def test_untagged_build_is_told_it_cannot_compare(qtbot):
    m = _manager(FakeTransport({}, release=release_json()), version="abc1234")
    m.check(None, manual=True)
    _wait_checked(qtbot, m)
    assert m.dialog is None and "wasn't built from a release tag" in m.infos[0]


def test_newer_release_opens_dialog_notify_only(qtbot):
    m = _manager(FakeTransport({}, release=release_json()))
    m.check(None, manual=False)
    _wait_checked(qtbot, m)
    assert m.dialog is not None and m.dialog.isVisible()
    qtbot.addWidget(m.dialog)
    assert m.dialog.install_button is None  # can't replace a Python install
    assert "git pull" in m.dialog.status.text()
    assert m.dialog.page_button.isEnabled()


def test_automatic_check_records_time_and_is_quiet_on_error(qtbot, monkeypatch):
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: warned.append(a))
    s = FakeSettings()
    m = _manager(FakeTransport({}, error="offline"), settings=s)
    m.check(None, manual=False)
    _wait_checked(qtbot, m)
    assert s.update_last_check and warned == []
    m.check(None, manual=True)
    _wait_checked(qtbot, m)
    assert "offline" in warned[0][2]


def test_skip_this_version(qtbot):
    s = FakeSettings()
    m = _manager(FakeTransport({}, release=release_json()), settings=s)
    m.check(None, manual=False)
    _wait_checked(qtbot, m)
    qtbot.addWidget(m.dialog)
    m.dialog.skip_button.click()
    assert s.update_skipped_version == "v9.9.9"
    assert not m.dialog.isVisible()
    m.dialog = None
    m.check(None, manual=False)
    _wait_checked(qtbot, m)
    assert m.dialog is None  # skipped: quiet for automatic checks


def test_schedule_startup_check_policy(qtbot, monkeypatch):
    monkeypatch.delenv(um.DISABLE_ENV, raising=False)
    s = FakeSettings()
    m = _manager(FakeTransport({}, release=release_json(tag="v2.2.1")), settings=s)
    s.update_last_check = datetime.now(timezone.utc).isoformat()
    assert not m.schedule_startup_check(None, delay_ms=0)
    s.update_last_check = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    s.check_updates_automatically = False
    assert not m.schedule_startup_check(None, delay_ms=0)
    s.check_updates_automatically = True
    assert m.schedule_startup_check(None, delay_ms=0)
    assert not m.schedule_startup_check(None, delay_ms=0)  # once per process
    qtbot.waitUntil(lambda: s.update_last_check.startswith(
        datetime.now(timezone.utc).strftime("%Y-%m-%d")), timeout=5000)
    _wait_checked(qtbot, m)
    assert m.infos == []  # automatic + up to date: nothing shown


def test_disable_env_turns_off_startup_check(monkeypatch):
    monkeypatch.setenv(um.DISABLE_ENV, "1")
    m = _manager(FakeTransport({}, release=release_json()))
    assert not m.schedule_startup_check(None, delay_ms=0)


@pytest.fixture
def signer():
    s = MinisignTestSigner()
    set_update_signing_public_key_for_tests(s.public_key)
    yield s
    set_update_signing_public_key_for_tests("")


def _signed_files(tmp_path, signer):
    pkg = make_bundle(tmp_path, marker="new")
    sums = sha256sums(pkg)
    return {PKG: pkg.read_bytes(), "SHA256SUMS": sums,
            "SHA256SUMS.minisig": signer.sign(sums, "GitMgr v9.9.9 SHA256SUMS")}


def test_install_and_restart(qtbot, tmp_path, signer, monkeypatch):
    install_dir = make_installed_bundle(tmp_path / "opt" / "gitmgr")
    info = InstallInfo(InstallKind.PORTABLE_LINUX, install_dir, "")
    t = FakeTransport(_signed_files(tmp_path, signer), release=release_json())
    m = _manager(t, install=info)
    monkeypatch.setattr("gitmgr.core.update.platform.machine", lambda: "x86_64")
    launched, quit_called = [], []
    m._launch = lambda exe: launched.append(exe) or True
    monkeypatch.setattr(um.QApplication, "quit", lambda *a: quit_called.append(True))
    m.check(None, manual=True)
    _wait_checked(qtbot, m)
    qtbot.addWidget(m.dialog)
    assert m.dialog.install_button is not None
    m.dialog.install_button.click()
    qtbot.waitUntil(lambda: bool(launched), timeout=10000)
    assert launched == [install_dir / "gitmgr"]
    assert "new" in (install_dir / "gitmgr").read_text()
    assert quit_called
    assert m._download_dir is None  # downloads cleaned up


def test_install_bad_signature_shows_error_and_installs_nothing(qtbot, tmp_path, signer,
                                                               monkeypatch):
    install_dir = make_installed_bundle(tmp_path / "opt" / "gitmgr")
    info = InstallInfo(InstallKind.PORTABLE_LINUX, install_dir, "")
    files = _signed_files(tmp_path, signer)
    files["SHA256SUMS.minisig"] = MinisignTestSigner().sign(files["SHA256SUMS"],
                                                            "GitMgr v9.9.9 SHA256SUMS")
    m = _manager(FakeTransport(files, release=release_json()), install=info)
    monkeypatch.setattr("gitmgr.core.update.platform.machine", lambda: "x86_64")
    m._launch = lambda exe: pytest.fail("restarted after a failed check")
    m.check(None, manual=True)
    _wait_checked(qtbot, m)
    qtbot.addWidget(m.dialog)
    m.dialog.install_button.click()
    qtbot.waitUntil(lambda: not m.dialog.busy, timeout=10000)
    assert "different key" in m.dialog.status.text()
    assert "old" in (install_dir / "gitmgr").read_text()
    assert m.dialog.install_button.isEnabled()


def test_cancel_download(qtbot, tmp_path, signer, monkeypatch):
    install_dir = make_installed_bundle(tmp_path / "opt" / "gitmgr")
    info = InstallInfo(InstallKind.PORTABLE_LINUX, install_dir, "")
    m = _manager(FakeTransport(_signed_files(tmp_path, signer), release=release_json()),
                 install=info)
    monkeypatch.setattr("gitmgr.core.update.platform.machine", lambda: "x86_64")
    m.check(None, manual=True)
    _wait_checked(qtbot, m)
    qtbot.addWidget(m.dialog)
    real = uf.download_verified_update

    def slow(*a, **kw):
        kw["cancelled"]  # the worker passes a cancel callback
        m._install_worker.cancel()
        return real(*a, **kw)

    monkeypatch.setattr(uf, "download_verified_update", slow)
    m.dialog.install_button.click()
    qtbot.waitUntil(lambda: not m.dialog.busy, timeout=10000)
    assert "cancelled" in m.dialog.status.text()
    assert "old" in (install_dir / "gitmgr").read_text()


def test_help_menu_has_check_for_updates(qtbot, monkeypatch):
    from gitmgr.views.main_window import MainWindow

    calls = []
    fake = type("M", (), {"check": lambda self, parent, manual: calls.append(manual)})()
    monkeypatch.setattr(um, "_manager", fake)
    w = MainWindow()
    qtbot.addWidget(w)
    action = w._check_updates_action
    assert action.text() == "Check for &Updates…"
    help_menu = next(a.menu() for a in w.menuBar().actions() if a.text() == "&Help")
    assert action in help_menu.actions()
    action.trigger()
    assert calls == [True]


def test_preferences_has_automatic_update_checkbox(qtbot):
    from gitmgr.views.preferences_dialog import PreferencesDialog

    d = PreferencesDialog()
    qtbot.addWidget(d)
    box = d._general_tab._update_check
    assert box.text() == "Check for updates automatically"
    before = box.isChecked()
    box.setChecked(not before)
    assert d._general_tab._settings.check_updates_automatically is (not before)
    box.setChecked(before)


def test_launch_starts_a_detached_process(tmp_path):
    marker = tmp_path / "started"
    exe = tmp_path / "gitmgr"
    exe.write_text(f"#!/bin/sh\necho \"$PYINSTALLER_RESET_ENVIRONMENT\" > {marker}\n")
    exe.chmod(0o755)
    m = _manager(FakeTransport({}, release=release_json()))
    assert m._launch(exe)
    import time
    for _ in range(50):
        if marker.exists() and marker.read_text().strip():
            break
        time.sleep(0.1)
    assert marker.read_text().strip() == "1"


def test_check_survives_its_window_closing(qtbot):
    import threading

    from PySide6.QtWidgets import QWidget

    gate = threading.Event()

    class Slow(FakeTransport):
        def latest_release_json(self):
            gate.wait(5)
            return super().latest_release_json()

    parent = QWidget()
    destroyed = []
    parent.destroyed.connect(lambda: destroyed.append(True))
    m = _manager(Slow({}, release=release_json()))
    m.check(parent, manual=False)
    parent.deleteLater()
    qtbot.waitUntil(lambda: bool(destroyed), timeout=5000)
    gate.set()
    qtbot.waitUntil(lambda: not m.checking, timeout=5000)
    assert m.dialog is not None and m.dialog.parent() is None
    qtbot.addWidget(m.dialog)
