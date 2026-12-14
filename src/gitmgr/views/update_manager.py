"""Help ▸ Check for Updates: the check, the dialog, install and restart.

The design follows zterminal's and zmail's UpdateManager: an automatic check
at most once a day (Preferences ▸ General ▸ "Check for updates
automatically"), a manual check from the Help menu, "Skip This Version",
and an install that only happens after the signature and checksum verify.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from loguru import logger
from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QThreadPool, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget
from shiboken6 import isValid

from gitmgr.constants import APP_NAME, APP_VERSION
from gitmgr.core import update as upd
from gitmgr.core import update_fetch, update_install
from gitmgr.views.update_dialog import UpdateDialog
from gitmgr.workers.update_worker import UpdateCheckWorker, UpdateInstallWorker

STARTUP_CHECK_DELAY_MS = 5000
# Set to 1 to turn off the automatic check (CI, screenshots, packaging).
DISABLE_ENV = "GITMGR_DISABLE_UPDATE_CHECK"


def _live(widget):
    """The window a check started from may be closed by the time it answers."""
    return widget if widget is not None and isValid(widget) else None


class UpdateManager(QObject):
    def __init__(self, settings=None, transports_factory=None, install_info=None,
                 version: str = APP_VERSION, thread_pool: QThreadPool | None = None,
                 parent=None):
        super().__init__(parent)
        if settings is None:
            from gitmgr.utils.settings import SettingsManager
            settings = SettingsManager()
        self._settings = settings
        self._transports_factory = transports_factory or (
            lambda: update_fetch.default_transports(f"{APP_NAME}/{version}"))
        self._install = install_info or update_install.detect_install()
        self._current = upd.running_version(version)
        self._pool = thread_pool or QThreadPool.globalInstance()
        self._check_worker = None
        self._install_worker = None
        self._download_dir: Path | None = None
        self.dialog: UpdateDialog | None = None
        self._startup_scheduled = False

    @property
    def current(self) -> upd.RunningVersion:
        return self._current

    @property
    def install_info(self) -> update_install.InstallInfo:
        return self._install

    @property
    def checking(self) -> bool:
        return self._check_worker is not None

    # ── Checking ──

    def schedule_startup_check(self, parent: QWidget | None,
                               delay_ms: int = STARTUP_CHECK_DELAY_MS) -> bool:
        """Once per process: an automatic check a few seconds after startup."""
        if self._startup_scheduled or os.environ.get(DISABLE_ENV) == "1":
            return False
        if self._install.install_dir is not None and self._install.can_install:
            if update_install.cleanup_previous_install(self._install.install_dir):
                logger.info("Removed the copy kept by the last update")
        last = self._last_check()
        if not upd.should_check_at_startup(self._settings.check_updates_automatically,
                                           last, datetime.now(timezone.utc)):
            return False
        self._startup_scheduled = True
        QTimer.singleShot(delay_ms, lambda: self.check(parent, manual=False))
        return True

    def _last_check(self) -> datetime | None:
        raw = self._settings.update_last_check
        if not raw:
            return None
        try:
            return datetime.fromisoformat(raw)
        except ValueError:
            return None

    def check(self, parent: QWidget | None = None, manual: bool = True) -> None:
        if self.dialog is not None and isValid(self.dialog) and self.dialog.isVisible():
            if manual:
                self.dialog.raise_()
                self.dialog.activateWindow()
            return
        if self._check_worker is not None:
            return
        worker = UpdateCheckWorker(self._transports_factory())
        self._check_worker = worker
        worker.signals.finished.connect(lambda r: self._on_checked(r, parent, manual))
        worker.signals.error.connect(lambda m, _tb: self._on_check_failed(m, parent, manual))
        self._pool.start(worker)

    def _record_automatic_check(self, manual: bool):
        if not manual:
            self._settings.update_last_check = datetime.now(timezone.utc).isoformat(
                timespec="seconds")

    def _on_check_failed(self, message: str, parent, manual: bool):
        self._check_worker = None
        parent = _live(parent)
        self._record_automatic_check(manual)
        logger.info("Update check failed: {}", message)
        if manual:
            QMessageBox.warning(parent, "Check for Updates",
                                f"GitMgr couldn't check for updates.\n\n{message}")

    def _on_checked(self, result: dict, parent, manual: bool):
        self._check_worker = None
        parent = _live(parent)
        self._record_automatic_check(manual)
        release: upd.ReleaseInfo = result["release"]
        self._transport = result["transport"]
        cur = self._current
        logger.info("Update check via {}: latest {}, running {}",
                    getattr(self._transport, "label", "?"), release.tag, cur.raw)
        if not cur.valid:
            logger.info("Update check: running version {!r} is not a release", cur.raw)
            if manual:
                self._info(parent, "Check for Updates",
                           f"This build of GitMgr ({cur.raw}) wasn't built from a release "
                           "tag, so GitMgr can't tell whether "
                           f"{release.version_string} is newer.\n\n"
                           f"The latest release is GitMgr {release.version_string}.")
            return
        if upd.should_offer(release, cur, self._settings.update_skipped_version, manual):
            logger.info("Offering GitMgr {} ({})", release.version_string,
                        "install" if self._install.can_install else "notify only")
            self._show_dialog(release, parent)
            return
        if manual:
            if upd.is_newer_version(release.tag, cur.release):
                text = f"GitMgr {release.version_string} is a prerelease or draft, so it isn't offered."
            elif cur.is_dev and upd.SemVer.compare(release.version,
                                                   upd.SemVer.parse(cur.release)) == 0:
                text = (f"GitMgr {release.version_string} is the latest release; "
                        f"this development build ({cur.raw}) is based on it.")
            else:
                text = (f"You're up to date. GitMgr {cur.release} is the latest version.")
            self._info(parent, "Check for Updates", text)

    def _info(self, parent, title: str, text: str):
        QMessageBox.information(parent, title, text)

    # ── The dialog ──

    def _show_dialog(self, release: upd.ReleaseInfo, parent):
        self._release = release
        if self.dialog is not None and isValid(self.dialog):
            self.dialog.deleteLater()
        dlg = UpdateDialog(release, self._current, self._install, parent)
        dlg.install_requested.connect(self._start_install)
        dlg.open_page_requested.connect(self._open_release_page)
        dlg.skip_requested.connect(self._skip)
        dlg.cancel_requested.connect(self._cancel_install)
        self.dialog = dlg
        dlg.show()

    def _open_release_page(self):
        url = self._release.html_url
        if not upd.is_trusted_release_page_url(url):
            url = upd.RELEASES_PAGE_URL
        QDesktopServices.openUrl(QUrl(url))

    def _skip(self):
        self._settings.update_skipped_version = self._release.tag

    # ── Installing ──

    def _start_install(self):
        if not self._install.can_install or self._install_worker is not None:
            return
        self._download_dir = Path(tempfile.mkdtemp(prefix="gitmgr-update-"))
        worker = UpdateInstallWorker(self._release, self._transport, self._download_dir,
                                     self._install.install_dir)
        self._install_worker = worker
        worker.signals.message.connect(lambda name: setattr(self, "_asset", name))
        worker.signals.progress.connect(
            lambda got, total: self.dialog and self.dialog.set_progress(
                getattr(self, "_asset", ""), got, total))
        worker.signals.finished.connect(self._on_installed)
        worker.signals.error.connect(lambda m, _tb: self._on_install_failed(m))
        self._pool.start(worker)

    def _cancel_install(self):
        if self._install_worker is not None:
            # Reported back through error() as "The download was cancelled."
            self._install_worker.cancel()

    def _cleanup_download(self):
        if self._download_dir is not None:
            shutil.rmtree(self._download_dir, ignore_errors=True)
            self._download_dir = None

    def _on_install_failed(self, message: str):
        self._install_worker = None
        self._cleanup_download()
        logger.warning("Update not installed: {}", message)
        if self.dialog is not None:
            self.dialog.show_error(message)

    def _on_installed(self, result: dict):
        self._install_worker = None
        self._cleanup_download()
        exe = Path(result["executable"])
        logger.info("Installed GitMgr {} at {}", self._release.version_string, exe)
        if self.dialog is not None:
            self.dialog.set_busy(False)
            self.dialog.accept()
        self.restart(exe)

    def restart(self, exe: Path) -> bool:
        """Close the windows and start the new version. False if one refused."""
        app = QApplication.instance()
        QApplication.closeAllWindows()
        if any(w.isVisible() for w in QApplication.topLevelWidgets()
               if w.inherits("QMainWindow")):
            self._info(None, "Software Update",
                       f"GitMgr {self._release.version_string} is installed. Quit and "
                       "start GitMgr again to use it.")
            return False
        if not self._launch(exe):
            self._info(None, "Software Update",
                       f"GitMgr {self._release.version_string} is installed, but it "
                       "couldn't be started. Start GitMgr again to use it.")
        if app is not None:
            app.quit()
        return True

    def _launch(self, exe: Path) -> bool:
        proc = QProcess()
        proc.setProgram(str(exe))
        proc.setArguments([])
        env = QProcessEnvironment()
        for key, value in update_install.restart_environment(dict(os.environ)).items():
            env.insert(key, value)
        proc.setProcessEnvironment(env)
        ok = proc.startDetached()
        return bool(ok[0] if isinstance(ok, tuple) else ok)


_manager: UpdateManager | None = None


def get_update_manager() -> UpdateManager:
    global _manager
    if _manager is None:
        _manager = UpdateManager()
    return _manager


def set_update_manager_for_tests(manager: UpdateManager | None) -> None:
    global _manager
    _manager = manager
