"""Dialog for cloning a remote Git repository."""

from __future__ import annotations

import os
import re

from loguru import logger
from PySide6.QtCore import QThreadPool, Signal, Slot
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from gitmgr.core.credentials import (
    extract_host,
    is_authentication_error,
    is_ssh_authentication_error,
    is_ssh_url,
    resolve_preferred_ssh_key,
)
from gitmgr.workers.clone_worker import CloneWorker


def _repo_name_from_url(url: str) -> str:
    """Extract repository name from a clone URL.

    Handles HTTPS and SSH URLs, stripping any trailing .git suffix.

    Examples:
        https://github.com/user/repo.git -> repo
        git@github.com:user/repo.git     -> repo
        https://github.com/user/repo     -> repo
    """
    # Strip trailing slashes and .git suffix
    url = url.rstrip("/")
    if url.endswith(".git"):
        url = url[:-4]

    # Get the last path component
    # Works for both https://host/user/repo and git@host:user/repo
    match = re.search(r"[/:]([^/:]+)$", url)
    if match:
        return match.group(1)
    return ""


class CloneDialog(QDialog):
    """Dialog for cloning a remote Git repository.

    Provides URL input, destination path picker, and progress feedback.

    Signals:
        clone_completed(str): Emitted with the cloned repository path on success.
        connection_help_requested(str, str): url, error message for auth failures.
    """

    clone_completed = Signal(str)
    connection_help_requested = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Clone Repository")
        self.setMinimumWidth(500)
        self._worker: CloneWorker | None = None
        self._pending_url = ""
        self._pending_username: str | None = None
        self._pending_password: str | None = None
        self._pending_ssh_key: str | None = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # URL input
        url_label = QLabel("Repository URL:")
        layout.addWidget(url_label)

        self._url_edit = QLineEdit()
        self._url_edit.setPlaceholderText("https://... or git@...")
        self._url_edit.textChanged.connect(self._on_url_changed)
        layout.addWidget(self._url_edit)

        # Path picker
        path_label = QLabel("Clone to:")
        layout.addWidget(path_label)

        path_row = QHBoxLayout()
        self._path_edit = QLineEdit()
        default_base = os.path.expanduser("~/Projects")
        self._path_edit.setText(default_base)
        path_row.addWidget(self._path_edit, stretch=1)

        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._on_browse)
        path_row.addWidget(browse_btn)
        layout.addLayout(path_row)

        # Progress bar (hidden until clone starts)
        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 0)  # Indeterminate
        self._progress_bar.hide()
        layout.addWidget(self._progress_bar)

        self._status_label = QLabel("")
        self._status_label.setStyleSheet("color: gray; font-size: 11px;")
        self._status_label.hide()
        layout.addWidget(self._status_label)

        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self._cancel_btn = QPushButton("Cancel")
        self._cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(self._cancel_btn)

        self._clone_btn = QPushButton("Clone")
        self._clone_btn.setDefault(True)
        self._clone_btn.clicked.connect(self._on_clone)
        btn_layout.addWidget(self._clone_btn)

        layout.addLayout(btn_layout)

    @Slot(str)
    def _on_url_changed(self, url: str):
        """Update the destination path when the URL changes."""
        name = _repo_name_from_url(url.strip())
        if name:
            base = os.path.expanduser("~/Projects")
            self._path_edit.setText(os.path.join(base, name))

    @Slot()
    def _on_browse(self):
        """Open a directory picker for the clone destination."""
        current = self._path_edit.text().strip()
        start_dir = current if os.path.isdir(current) else os.path.expanduser("~")
        directory = QFileDialog.getExistingDirectory(
            self, "Select Clone Destination", start_dir
        )
        if directory:
            self._path_edit.setText(directory)

    def retry_clone(
        self,
        username: str | None = None,
        password: str | None = None,
        preferred_ssh_key: str | None = None,
    ):
        """Retry cloning with updated credentials."""
        self._pending_username = username
        self._pending_password = password
        self._pending_ssh_key = preferred_ssh_key
        self._start_clone()

    @Slot()
    def _on_clone(self):
        """Validate inputs, disable the form, and start the clone worker."""
        url = self._url_edit.text().strip()
        path = self._path_edit.text().strip()

        if not url:
            QMessageBox.warning(self, "Missing URL", "Please enter a repository URL.")
            return
        if not path:
            QMessageBox.warning(
                self, "Missing Path", "Please enter a destination path."
            )
            return

        self._pending_url = url
        if self._pending_ssh_key is None and is_ssh_url(url):
            host = extract_host(url)
            self._pending_ssh_key = resolve_preferred_ssh_key(host)
        self._start_clone()

    def _start_clone(self):
        url = self._pending_url or self._url_edit.text().strip()
        path = self._path_edit.text().strip()
        if not url or not path:
            return

        self._set_inputs_enabled(False)
        self._progress_bar.setRange(0, 0)
        self._progress_bar.show()
        self._status_label.setText("Cloning...")
        self._status_label.show()

        self._worker = CloneWorker(
            url=url,
            path=path,
            username=self._pending_username,
            password=self._pending_password,
            preferred_ssh_key=self._pending_ssh_key,
        )
        self._worker.signals.progress.connect(self._on_progress)
        self._worker.signals.message.connect(self._on_message)
        self._worker.signals.finished.connect(self._on_finished)
        self._worker.signals.error.connect(self._on_error)

        QThreadPool.globalInstance().start(self._worker)

    @Slot(int, int)
    def _on_progress(self, current: int, total: int):
        """Update the progress bar."""
        if total > 0:
            self._progress_bar.setRange(0, total)
            self._progress_bar.setValue(current)

    @Slot(str)
    def _on_message(self, message: str):
        """Update the status label with clone progress messages."""
        self._status_label.setText(message)

    @Slot(object)
    def _on_finished(self, result):
        """Handle successful clone completion."""
        path = self._path_edit.text().strip()
        logger.info("Clone completed: {}", path)
        self.clone_completed.emit(path)
        self.accept()

    @Slot(str, str)
    def _on_error(self, message: str, tb: str):
        """Handle clone failure."""
        logger.error("Clone failed: {}", message)
        self._progress_bar.hide()
        self._status_label.hide()
        self._set_inputs_enabled(True)

        if is_authentication_error(message):
            focus = "ssh" if is_ssh_authentication_error(message) else "https"
            reply = QMessageBox.question(
                self,
                "Authentication Required",
                f"Clone failed due to authentication:\n\n{message}\n\n"
                "Open the GitHub Connection Assistant to set up access?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.connection_help_requested.emit(
                    self._url_edit.text().strip(),
                    message,
                )
            return

        QMessageBox.warning(
            self, "Clone Failed", f"Failed to clone repository:\n\n{message}"
        )

    def _set_inputs_enabled(self, enabled: bool):
        """Enable or disable all input widgets."""
        self._url_edit.setEnabled(enabled)
        self._path_edit.setEnabled(enabled)
        self._clone_btn.setEnabled(enabled)

    def reject(self):
        """Cancel the clone operation if running, then close."""
        if self._worker is not None:
            self._worker.cancel()
            self._worker = None
        super().reject()
