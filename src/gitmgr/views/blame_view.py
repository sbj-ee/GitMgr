"""Blame view showing line-by-line attribution."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.datatypes import BlameLineInfo
from gitmgr.utils.constants import mono_font
from gitmgr.utils.theme import get_theme_colors


class BlameView(QWidget):
    """Displays blame annotations alongside source code."""

    commit_reveal_requested = Signal(str)  # full commit OID

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._path_label = QLabel("")
        self._path_label.setStyleSheet("font-weight: bold; padding: 4px;")
        layout.addWidget(self._path_label)

        self._table = QTableWidget()
        self._table.setColumnCount(4)
        self._table.setHorizontalHeaderLabels(
            ["SHA", "Author", "Date", "Content"]
        )
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self._table.verticalHeader().setVisible(True)
        self._table.verticalHeader().setDefaultSectionSize(20)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)

        self._table.setFont(mono_font())

        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)

        self._table.cellDoubleClicked.connect(self._on_cell_double_clicked)
        layout.addWidget(self._table)

    def _on_cell_double_clicked(self, row: int, col: int):
        """Navigate to commit when SHA column is double-clicked."""
        if col == 0:  # SHA column
            item = self._table.item(row, 0)
            if item:
                full_oid = item.data(Qt.ItemDataRole.UserRole)
                if full_oid:
                    self.commit_reveal_requested.emit(full_oid)

    def display_blame(self, path: str, blame_lines: list[BlameLineInfo]):
        """Display blame results."""
        self._path_label.setText(f"Blame: {path}")
        self._table.setRowCount(len(blame_lines))

        # Assign colors to unique commits (theme-aware)
        commit_colors = {}
        colors = get_theme_colors()
        palette = [
            colors["blame_bg_1"],
            colors["blame_bg_2"],
            colors["blame_bg_3"],
            colors["blame_bg_4"],
            colors["blame_bg_5"],
            colors["blame_bg_6"],
        ]

        for i, line in enumerate(blame_lines):
            short_oid = line.commit_oid[:7]

            if short_oid not in commit_colors:
                color_idx = len(commit_colors) % len(palette)
                commit_colors[short_oid] = palette[color_idx]

            bg = commit_colors[short_oid]

            sha_item = QTableWidgetItem(short_oid)
            sha_item.setBackground(bg)
            sha_item.setData(Qt.ItemDataRole.UserRole, line.commit_oid)
            self._table.setItem(i, 0, sha_item)

            author_item = QTableWidgetItem(line.author_name)
            author_item.setBackground(bg)
            self._table.setItem(i, 1, author_item)

            date_str = line.author_date.strftime("%Y-%m-%d")
            date_item = QTableWidgetItem(date_str)
            date_item.setBackground(bg)
            self._table.setItem(i, 2, date_item)

            content_item = QTableWidgetItem(line.content)
            content_item.setBackground(bg)
            self._table.setItem(i, 3, content_item)

            self._table.setVerticalHeaderItem(
                i, QTableWidgetItem(str(line.line_number))
            )

    def clear(self):
        """Clear the blame display."""
        self._path_label.setText("")
        self._table.setRowCount(0)
