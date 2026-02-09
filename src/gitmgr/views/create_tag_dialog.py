"""Dialog for creating lightweight or annotated tags."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QTextEdit,
    QVBoxLayout,
)


class CreateTagDialog(QDialog):
    """Dialog for creating a new tag (lightweight or annotated)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Create Tag")
        self.setMinimumWidth(400)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        form = QFormLayout()

        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText("Tag name")
        form.addRow("Name:", self._name_edit)

        self._annotated_check = QCheckBox("Annotated")
        self._annotated_check.toggled.connect(self._on_annotated_toggled)
        form.addRow("", self._annotated_check)

        self._message_edit = QTextEdit()
        self._message_edit.setPlaceholderText("Tag message...")
        self._message_edit.setMaximumHeight(100)
        self._message_edit.hide()
        form.addRow("Message:", self._message_edit)

        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_annotated_toggled(self, checked: bool):
        """Show/hide message field based on annotated checkbox."""
        self._message_edit.setVisible(checked)

    def _on_accept(self):
        if not self._name_edit.text().strip():
            return
        if self._annotated_check.isChecked() and not self._message_edit.toPlainText().strip():
            return
        self.accept()

    def tag_name(self) -> str:
        return self._name_edit.text().strip()

    def is_annotated(self) -> bool:
        return self._annotated_check.isChecked()

    def tag_message(self) -> str:
        return self._message_edit.toPlainText().strip()
