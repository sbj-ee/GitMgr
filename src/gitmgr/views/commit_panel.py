"""Commit message editor and commit action panel."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class CommitPanel(QWidget):
    """Commit message editor with commit and amend buttons.

    Signals:
        commit_requested(str, bool): message, is_amend
    """

    commit_requested = Signal(str, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        label = QLabel("Commit Message")
        label.setStyleSheet("font-weight: bold;")
        layout.addWidget(label)

        self._message_edit = QPlainTextEdit()
        self._message_edit.setPlaceholderText(
            "Enter commit message...\n\n"
            "First line is the subject (keep under 72 chars).\n"
            "Add a blank line then a longer description."
        )
        self._message_edit.setMaximumHeight(120)
        self._message_edit.textChanged.connect(self._on_text_changed)
        layout.addWidget(self._message_edit)

        # Action bar
        actions = QHBoxLayout()

        self._amend_check = QCheckBox("Amend")
        self._amend_check.setToolTip("Amend the last commit")
        actions.addWidget(self._amend_check)

        actions.addStretch()

        self._commit_btn = QPushButton("Commit")
        self._commit_btn.setEnabled(False)
        self._commit_btn.setDefault(True)
        self._commit_btn.clicked.connect(self._on_commit)
        actions.addWidget(self._commit_btn)

        layout.addLayout(actions)

    @Slot()
    def _on_text_changed(self):
        has_text = bool(self._message_edit.toPlainText().strip())
        self._commit_btn.setEnabled(has_text)

    @Slot()
    def _on_commit(self):
        message = self._message_edit.toPlainText().strip()
        if message:
            is_amend = self._amend_check.isChecked()
            self.commit_requested.emit(message, is_amend)

    def clear_message(self):
        """Clear the message editor after a successful commit."""
        self._message_edit.clear()
        self._amend_check.setChecked(False)

    def set_amend_message(self, message: str):
        """Pre-fill with the last commit message for amending."""
        self._message_edit.setPlainText(message)
        self._amend_check.setChecked(True)

    @property
    def message(self) -> str:
        return self._message_edit.toPlainText().strip()

    @property
    def is_amend(self) -> bool:
        return self._amend_check.isChecked()
