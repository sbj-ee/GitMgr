"""Search in files panel (git grep UI)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from gitmgr.utils.constants import mono_font


class GrepPanel(QWidget):
    """Panel for searching file contents via git grep."""

    result_selected = Signal(str, int)  # path, line_number
    search_requested = Signal(str, bool)  # pattern, case_sensitive

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        header = QLabel("Search in Files")
        header.setStyleSheet("font-weight: bold; padding: 4px;")
        layout.addWidget(header)

        # Search bar
        search_row = QHBoxLayout()
        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Search pattern...")
        self._search_input.returnPressed.connect(self._on_search)
        search_row.addWidget(self._search_input)

        self._case_check = QCheckBox("Aa")
        self._case_check.setChecked(True)
        self._case_check.setToolTip("Case sensitive")
        search_row.addWidget(self._case_check)

        self._search_btn = QPushButton("Search")
        self._search_btn.clicked.connect(self._on_search)
        search_row.addWidget(self._search_btn)
        layout.addLayout(search_row)

        # Count label
        self._count_label = QLabel("")
        self._count_label.setStyleSheet("color: #6a737d; font-size: 11px; padding: 2px;")
        layout.addWidget(self._count_label)

        # Results list
        self._results_list = QListWidget()
        self._results_list.setFont(mono_font())
        self._results_list.itemClicked.connect(self._on_result_clicked)
        layout.addWidget(self._results_list)

    def _on_search(self):
        """Emit search signal."""
        pattern = self._search_input.text().strip()
        if pattern:
            self.search_requested.emit(pattern, self._case_check.isChecked())

    def display_results(self, results: list):
        """Display grep results.

        Args:
            results: List of GrepResult (path, line_number, content).
        """
        self._results_list.clear()
        for r in results:
            text = f"{r.path}:{r.line_number} — {r.content.strip()}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, (r.path, r.line_number))
            self._results_list.addItem(item)
        self._count_label.setText(f"{len(results)} result(s)")

    def _on_result_clicked(self, item: QListWidgetItem):
        """Emit result_selected with path and line number."""
        data = item.data(Qt.ItemDataRole.UserRole)
        if data:
            path, line_number = data
            self.result_selected.emit(path, line_number)

    def clear_results(self):
        """Clear all results."""
        self._results_list.clear()
        self._count_label.setText("")
