"""Credential prompt dialog for authentication failures."""

from __future__ import annotations

from PySide6.QtCore import Slot
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)


class CredentialPromptDialog(QDialog):
    """Prompts for username and PAT when authentication fails.

    Usage:
        dialog = CredentialPromptDialog("github.com", parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            username = dialog.username
            password = dialog.password
            save = dialog.save_credentials
    """

    def __init__(self, host: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Authentication Required")
        self.setMinimumWidth(400)
        self.setModal(True)

        self._host = host
        self.username: str = ""
        self.password: str = ""
        self.save_credentials: bool = False

        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        info = QLabel(
            f"Authentication failed for <b>{self._host}</b>.<br>"
            "Enter your username and Personal Access Token."
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        form = QFormLayout()
        self._username_edit = QLineEdit()
        self._username_edit.setPlaceholderText("GitHub username")
        form.addRow("Username:", self._username_edit)

        self._password_edit = QLineEdit()
        self._password_edit.setPlaceholderText("Personal Access Token")
        self._password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Token:", self._password_edit)
        layout.addLayout(form)

        self._save_cb = QCheckBox("Save credentials to git credential store")
        self._save_cb.setChecked(True)
        layout.addWidget(self._save_cb)

        btns = QHBoxLayout()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btns.addWidget(cancel_btn)
        btns.addStretch()

        ok_btn = QPushButton("Authenticate")
        ok_btn.setDefault(True)
        ok_btn.clicked.connect(self._on_accept)
        btns.addWidget(ok_btn)
        layout.addLayout(btns)

    @Slot()
    def _on_accept(self):
        self.username = self._username_edit.text().strip()
        self.password = self._password_edit.text().strip()
        self.save_credentials = self._save_cb.isChecked()
        if self.username and self.password:
            self.accept()
