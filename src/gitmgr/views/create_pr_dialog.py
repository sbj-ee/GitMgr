"""Dialog for creating a new pull request."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
)


class CreatePRDialog(QDialog):
    """Dialog to collect PR title, body, base branch, and draft flag."""

    def __init__(self, branches: list[str], default_base: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Create Pull Request")
        self.setMinimumWidth(500)
        self._setup_ui(branches, default_base)

    def _setup_ui(self, branches: list[str], default_base: str):
        layout = QVBoxLayout(self)

        form = QFormLayout()

        self._title_edit = QLineEdit()
        self._title_edit.setPlaceholderText("PR title...")
        form.addRow("Title:", self._title_edit)

        self._body_edit = QPlainTextEdit()
        self._body_edit.setPlaceholderText("Description (optional)...")
        self._body_edit.setMaximumHeight(150)
        form.addRow("Body:", self._body_edit)

        self._base_combo = QComboBox()
        self._base_combo.addItems(branches)
        if default_base and default_base in branches:
            self._base_combo.setCurrentText(default_base)
        form.addRow("Base branch:", self._base_combo)

        self._draft_check = QCheckBox("Create as draft")
        form.addRow("", self._draft_check)

        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @property
    def title(self) -> str:
        return self._title_edit.text().strip()

    @property
    def body(self) -> str:
        return self._body_edit.toPlainText().strip()

    @property
    def base_branch(self) -> str:
        return self._base_combo.currentText()

    @property
    def is_draft(self) -> bool:
        return self._draft_check.isChecked()
