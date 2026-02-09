"""Dialog for adding or editing a remote."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QVBoxLayout,
)


class RemoteDialog(QDialog):
    """Dialog to add or edit a git remote."""

    def __init__(self, parent=None, mode: str = "add", name: str = "", url: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Add Remote" if mode == "add" else "Edit Remote")
        self.setMinimumWidth(400)
        self._mode = mode
        self._setup_ui(name, url)

    def _setup_ui(self, name: str, url: str):
        layout = QVBoxLayout(self)

        form = QFormLayout()
        self._name_edit = QLineEdit(name)
        self._name_edit.setPlaceholderText("e.g. origin")
        if self._mode == "edit":
            self._name_edit.setReadOnly(True)
        form.addRow("Name:", self._name_edit)

        self._url_edit = QLineEdit(url)
        self._url_edit.setPlaceholderText("e.g. https://github.com/user/repo.git")
        form.addRow("URL:", self._url_edit)

        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_accept(self):
        if not self._name_edit.text().strip() or not self._url_edit.text().strip():
            return  # Don't accept empty fields
        self.accept()

    def remote_name(self) -> str:
        return self._name_edit.text().strip()

    def remote_url(self) -> str:
        return self._url_edit.text().strip()
