"""Reflog viewer showing HEAD history with undo capability."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.datatypes import ReflogEntry


class ReflogView(QWidget):
    """Displays reflog entries with undo options.

    Signals:
        undo_requested(str, bool): OID and whether to hard reset.
    """

    undo_requested = Signal(str, bool)  # oid, hard

    def __init__(self, parent=None):
        super().__init__(parent)
        self._entries: list[ReflogEntry] = []
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        header = QHBoxLayout()
        self._header_label = QLabel("Reflog (HEAD)")
        self._header_label.setStyleSheet("font-weight: bold; padding: 4px;")
        header.addWidget(self._header_label)
        layout.addLayout(header)

        self._table = QTableWidget()
        self._table.setColumnCount(4)
        self._table.setHorizontalHeaderLabels(
            ["SHA", "Action", "Date", "Author"]
        )
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(24)
        self._table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._table.customContextMenuRequested.connect(self._on_context_menu)

        font = QFont("Menlo", 11)
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setFamilies(["Menlo", "Consolas", "DejaVu Sans Mono"])
        self._table.setFont(font)

        header_view = self._table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)

        layout.addWidget(self._table)

    def set_entries(self, entries: list[ReflogEntry]):
        """Display reflog entries."""
        self._entries = entries
        self._table.setRowCount(len(entries))

        for i, entry in enumerate(entries):
            short_oid = entry.oid[:7]
            date_str = entry.committer_date.strftime("%Y-%m-%d %H:%M")

            sha_item = QTableWidgetItem(short_oid)
            self._table.setItem(i, 0, sha_item)

            msg_item = QTableWidgetItem(entry.message)
            self._table.setItem(i, 1, msg_item)

            date_item = QTableWidgetItem(date_str)
            self._table.setItem(i, 2, date_item)

            author_item = QTableWidgetItem(entry.committer_name)
            self._table.setItem(i, 3, author_item)

        self._header_label.setText(f"Reflog ({len(entries)} entries)")

    @Slot()
    def _on_context_menu(self, pos):
        row = self._table.rowAt(pos.y())
        if row < 0 or row >= len(self._entries):
            return

        entry = self._entries[row]
        short_oid = entry.oid[:7]

        menu = QMenu(self)

        soft_action = menu.addAction(
            f"Reset to {short_oid} (keep changes)"
        )
        soft_action.triggered.connect(
            lambda: self.undo_requested.emit(entry.oid, False)
        )

        hard_action = menu.addAction(
            f"Reset to {short_oid} (discard changes)"
        )
        hard_action.triggered.connect(
            lambda: self.undo_requested.emit(entry.oid, True)
        )

        menu.exec(self._table.mapToGlobal(pos))

    def clear(self):
        """Clear the display."""
        self._entries = []
        self._table.setRowCount(0)
        self._header_label.setText("Reflog (HEAD)")
