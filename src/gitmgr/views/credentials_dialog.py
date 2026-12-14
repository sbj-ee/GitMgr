"""Dialog and widget for managing Git credentials (store/remove/test GitHub PATs)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.credentials import (
    get_stored_credential,
    git_credential_approve,
    git_credential_reject,
    verify_credential,
)


class CredentialsWidget(QWidget):
    """Widget for managing Git credential helper credentials for HTTPS remotes.

    Can be used standalone or embedded in a larger dialog (e.g., Preferences).
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()
        self._check_existing()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Host section
        host_group = QGroupBox("Remote Host")
        host_layout = QFormLayout(host_group)

        self._host_edit = QLineEdit()
        self._host_edit.setPlaceholderText("github.com")
        self._host_edit.setText("github.com")
        self._host_edit.editingFinished.connect(self._check_existing)
        host_layout.addRow("Host:", self._host_edit)
        layout.addWidget(host_group)

        self._status_label = QLabel("")
        self._status_label.setTextFormat(Qt.TextFormat.RichText)
        self._status_label.setWordWrap(True)
        layout.addWidget(self._status_label)

        # Credentials section
        cred_group = QGroupBox("Credentials")
        cred_layout = QFormLayout(cred_group)

        self._username_edit = QLineEdit()
        self._username_edit.setPlaceholderText("GitHub username")
        cred_layout.addRow("Username:", self._username_edit)

        self._token_edit = QLineEdit()
        self._token_edit.setPlaceholderText("Personal Access Token (ghp_...)")
        self._token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        cred_layout.addRow("Token:", self._token_edit)

        layout.addWidget(cred_group)

        # Action buttons
        btn_layout = QHBoxLayout()

        self._test_btn = QPushButton("Test Connection")
        self._test_btn.clicked.connect(self._on_test)
        btn_layout.addWidget(self._test_btn)

        self._save_btn = QPushButton("Save Credentials")
        self._save_btn.clicked.connect(self._on_save)
        btn_layout.addWidget(self._save_btn)

        self._remove_btn = QPushButton("Remove Credentials")
        self._remove_btn.clicked.connect(self._on_remove)
        self._remove_btn.setEnabled(False)
        btn_layout.addWidget(self._remove_btn)

        layout.addLayout(btn_layout)
        # Spare height goes below the sections, not inside them.
        layout.addStretch(1)

    @Slot()
    def _check_existing(self):
        """Check if credentials already exist for the current host."""
        host = self._host_edit.text().strip()
        if not host:
            self._status_label.setText("")
            self._remove_btn.setEnabled(False)
            return

        cred = get_stored_credential(host)
        if cred:
            username, _ = cred
            self._status_label.setText(
                f"<span style='color: green;'>Credentials found for {host} "
                f"(username: {username})</span>"
            )
            self._username_edit.setText(username)
            self._remove_btn.setEnabled(True)
        else:
            self._status_label.setText(
                f"<span style='color: gray;'>No credentials stored for {host}</span>"
            )
            self._remove_btn.setEnabled(False)

    @Slot()
    def _on_test(self):
        """Test the entered credentials."""
        host = self._host_edit.text().strip()
        username = self._username_edit.text().strip()
        password = self._token_edit.text().strip()

        if not all([host, username, password]):
            QMessageBox.warning(
                self, "Missing Fields",
                "Please fill in host, username, and token.",
            )
            return

        self._test_btn.setEnabled(False)
        self._test_btn.setText("Testing...")
        from PySide6.QtWidgets import QApplication
        QApplication.processEvents()

        success = verify_credential(host, username, password)

        self._test_btn.setEnabled(True)
        self._test_btn.setText("Test Connection")

        if success:
            QMessageBox.information(
                self, "Success",
                f"Authentication successful for {username}@{host}.",
            )
        else:
            QMessageBox.warning(
                self, "Failed",
                f"Authentication failed for {username}@{host}.\n\n"
                "Check that the token is valid and has the required scopes.",
            )

    @Slot()
    def _on_save(self):
        """Save credentials via git credential approve."""
        host = self._host_edit.text().strip()
        username = self._username_edit.text().strip()
        password = self._token_edit.text().strip()

        if not all([host, username, password]):
            QMessageBox.warning(
                self, "Missing Fields",
                "Please fill in host, username, and token.",
            )
            return

        success = git_credential_approve(host, username, password)
        if success:
            self._status_label.setText(
                f"<span style='color: green;'>Credentials saved for {host}</span>"
            )
            self._remove_btn.setEnabled(True)
            self._token_edit.clear()
        else:
            QMessageBox.warning(
                self, "Save Failed",
                "Failed to store credentials.\n\n"
                "Check your git credential helper configuration:\n"
                "  git config --global credential.helper",
            )

    @Slot()
    def _on_remove(self):
        """Remove credentials via git credential reject."""
        host = self._host_edit.text().strip()
        username = self._username_edit.text().strip()

        if not host or not username:
            QMessageBox.warning(
                self, "Missing Fields",
                "Please fill in host and username.",
            )
            return

        cred = get_stored_credential(host)
        if not cred:
            QMessageBox.information(
                self, "Not Found",
                f"No stored credentials found for {host}.",
            )
            return

        _, stored_password = cred

        reply = QMessageBox.question(
            self, "Remove Credentials",
            f"Remove stored credentials for {username}@{host}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        success = git_credential_reject(host, username, stored_password)
        if success:
            self._status_label.setText(
                f"<span style='color: gray;'>Credentials removed for {host}</span>"
            )
            self._remove_btn.setEnabled(False)
            self._username_edit.clear()
        else:
            QMessageBox.warning(
                self, "Remove Failed",
                "Failed to remove credentials.",
            )


class CredentialsDialog(QDialog):
    """Standalone dialog wrapping CredentialsWidget."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Manage Credentials")
        self.setMinimumWidth(480)

        layout = QVBoxLayout(self)
        layout.addWidget(CredentialsWidget(self))

        close_layout = QHBoxLayout()
        close_layout.addStretch()
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        close_layout.addWidget(close_btn)
        layout.addLayout(close_layout)
