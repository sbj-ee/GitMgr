"""Commit detail panel shown when a commit is selected in history."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.datatypes import CommitInfo


class CommitDetailView(QWidget):
    """Shows detailed info for a selected commit."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        self._sha_label = QLabel("")
        self._sha_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self._sha_label.setStyleSheet("font-family: Menlo, Consolas, 'DejaVu Sans Mono'; color: #666;")
        layout.addWidget(self._sha_label)

        self._author_label = QLabel("")
        layout.addWidget(self._author_label)

        self._date_label = QLabel("")
        self._date_label.setStyleSheet("color: #666;")
        layout.addWidget(self._date_label)

        self._message_edit = QPlainTextEdit()
        self._message_edit.setReadOnly(True)
        font = QFont("Menlo", 12)
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setFamilies(["Menlo", "Consolas", "DejaVu Sans Mono"])
        self._message_edit.setFont(font)
        layout.addWidget(self._message_edit)

    def display_commit(self, commit: CommitInfo):
        """Show details for a commit."""
        self._sha_label.setText(f"Commit: {commit.oid}")
        self._author_label.setText(
            f"Author: {commit.author_name} <{commit.author_email}>"
        )
        self._date_label.setText(
            f"Date: {commit.author_date.strftime('%Y-%m-%d %H:%M:%S %z')}"
        )
        self._message_edit.setPlainText(commit.message)

    def clear(self):
        """Clear the detail view."""
        self._sha_label.setText("")
        self._author_label.setText("")
        self._date_label.setText("")
        self._message_edit.clear()
