"""The "GitMgr X.Y.Z is available" dialog."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from gitmgr.core.update import ReleaseInfo, RunningVersion
from gitmgr.core.update_install import InstallInfo


class UpdateDialog(QDialog):
    """Offers one release. Emits what the user chose; the manager acts on it."""

    install_requested = Signal()
    open_page_requested = Signal()
    skip_requested = Signal()
    cancel_requested = Signal()

    def __init__(self, release: ReleaseInfo, current: RunningVersion,
                 install: InstallInfo, parent=None):
        super().__init__(parent)
        self._release = release
        self._install = install
        self._busy = False
        self.setWindowTitle("Software Update")
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        title = QLabel(f"<b>GitMgr {release.version_string} is available</b>")
        title.setObjectName("updateTitle")
        layout.addWidget(title)
        running = current.release + (" (development build)" if current.is_dev else "")
        intro = QLabel(f"You have GitMgr {running}.")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.notes = QTextBrowser()
        self.notes.setOpenExternalLinks(False)
        self.notes.setOpenLinks(False)
        self.notes.setMarkdown(release.notes or "No release notes.")
        self.notes.setMinimumHeight(180)
        layout.addWidget(self.notes, 1)

        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        if not install.can_install:
            self.status.setText(install.reason)
        else:
            self.status.setText("The update is checked against GitMgr's release "
                                "signature before anything is installed.")
        layout.addWidget(self.status)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        layout.addWidget(self.progress)

        self.buttons = QDialogButtonBox()
        if install.can_install:
            self.install_button = QPushButton("Install and Restart")
            self.install_button.setDefault(True)
            self.buttons.addButton(self.install_button, QDialogButtonBox.ButtonRole.AcceptRole)
            self.install_button.clicked.connect(self._on_install)
        else:
            self.install_button = None
        self.page_button = QPushButton("Open Release Page")
        self.buttons.addButton(self.page_button, QDialogButtonBox.ButtonRole.ActionRole)
        self.page_button.clicked.connect(self.open_page_requested)
        self.skip_button = QPushButton("Skip This Version")
        self.buttons.addButton(self.skip_button, QDialogButtonBox.ButtonRole.DestructiveRole)
        self.skip_button.clicked.connect(self._on_skip)
        self.later_button = QPushButton("Remind Me Later")
        self.buttons.addButton(self.later_button, QDialogButtonBox.ButtonRole.RejectRole)
        self.later_button.clicked.connect(self._on_later)
        layout.addWidget(self.buttons)

    @property
    def busy(self) -> bool:
        return self._busy

    def _on_install(self):
        self.set_busy(True)
        self.install_requested.emit()

    def _on_skip(self):
        self.skip_requested.emit()
        self.reject()

    def _on_later(self):
        if self._busy:
            self.cancel_requested.emit()
            self.later_button.setEnabled(False)
            self.status.setText("Cancelling…")
            return
        self.reject()

    def reject(self):
        if self._busy:
            self.cancel_requested.emit()
            return
        super().reject()

    def set_busy(self, busy: bool):
        self._busy = busy
        if self.install_button is not None:
            self.install_button.setEnabled(not busy)
        self.skip_button.setEnabled(not busy)
        self.page_button.setEnabled(not busy)
        self.later_button.setEnabled(True)
        self.later_button.setText("Cancel" if busy else "Remind Me Later")
        self.progress.setVisible(busy)
        if busy:
            self.progress.setRange(0, 0)
            self.status.setText("Downloading…")

    def set_progress(self, asset: str, received_kib: int, total_kib: int):
        if total_kib > 0:
            self.progress.setRange(0, total_kib)
            self.progress.setValue(min(received_kib, total_kib))
        else:
            self.progress.setRange(0, 0)
        self.status.setText(f"Downloading {asset}…")

    def show_error(self, message: str):
        self.set_busy(False)
        self.status.setText(message)
