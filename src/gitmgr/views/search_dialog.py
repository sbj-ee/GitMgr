"""Search dialog for finding commits by message, author, or file path."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from gitmgr.core.datatypes import CommitInfo


class SearchDialog(QDialog):
    """Dialog for searching commit history.

    Signals:
        commit_selected(CommitInfo): A commit was double-clicked.
    """

    commit_selected = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Search Commits")
        self.setMinimumSize(600, 400)
        self._results: list[CommitInfo] = []
        self._search_callback = None
        self._setup_ui()

    def set_search_callback(self, callback):
        """Set the function to call when searching.

        callback(query: str, field: str) -> list[CommitInfo]
        """
        self._search_callback = callback

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Search bar
        search_row = QHBoxLayout()

        self._field_combo = QComboBox()
        self._field_combo.addItems(["Message", "Author", "File Path"])
        search_row.addWidget(self._field_combo)

        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Search...")
        self._search_input.returnPressed.connect(self._do_search)
        search_row.addWidget(self._search_input, stretch=1)

        search_btn = QPushButton("Search")
        search_btn.clicked.connect(self._do_search)
        search_row.addWidget(search_btn)

        layout.addLayout(search_row)

        # Results
        self._result_count = QLabel("")
        layout.addWidget(self._result_count)

        self._result_list = QListWidget()
        self._result_list.setAlternatingRowColors(True)
        font = QFont("Menlo", 11)
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setFamilies(["Menlo", "Consolas", "DejaVu Sans Mono"])
        self._result_list.setFont(font)
        self._result_list.itemDoubleClicked.connect(self._on_item_double_clicked)
        layout.addWidget(self._result_list)

    @Slot()
    def _do_search(self):
        """Execute the search."""
        if not self._search_callback:
            return

        query = self._search_input.text().strip()
        if not query:
            return

        field_map = {
            "Message": "message",
            "Author": "author",
            "File Path": "path",
        }
        field = field_map[self._field_combo.currentText()]

        self._results = self._search_callback(query, field)
        self._result_list.clear()

        for commit in self._results:
            date_str = commit.author_date.strftime("%Y-%m-%d")
            text = f"{commit.short_oid}  {date_str}  {commit.author_name:20s}  {commit.summary}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, commit)
            self._result_list.addItem(item)

        self._result_count.setText(f"{len(self._results)} result(s)")

    @Slot(QListWidgetItem)
    def _on_item_double_clicked(self, item: QListWidgetItem):
        commit = item.data(Qt.ItemDataRole.UserRole)
        if commit:
            self.commit_selected.emit(commit)
