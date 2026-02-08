"""Commit history view with table and graph column."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QMenu,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.datatypes import CommitInfo
from gitmgr.models.commit_log_model import (
    COL_AUTHOR,
    COL_DATE,
    COL_GRAPH,
    COL_MESSAGE,
    COL_SHA,
    CommitLogModel,
    CommitLogRole,
)


class HistoryView(QWidget):
    """Commit history view with a table showing graph, message, author, date.

    Signals:
        commit_selected(CommitInfo): Emitted when a commit is clicked.
    """

    commit_selected = Signal(object)  # CommitInfo
    cherry_pick_requested = Signal(str)  # commit OID
    file_history_requested = Signal(str)  # file path (from commit detail)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._header_label = QLabel("Commit History")
        self._header_label.setStyleSheet("font-weight: bold; padding: 4px;")
        layout.addWidget(self._header_label)

        self._model = CommitLogModel(self)
        self._table = QTableView()
        self._table.setModel(self._model)
        self._table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self._table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self._table.setAlternatingRowColors(True)
        self._table.verticalHeader().setVisible(False)
        self._table.setShowGrid(False)

        # Column sizing
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(COL_GRAPH, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(COL_GRAPH, 80)
        header.setSectionResizeMode(COL_MESSAGE, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_AUTHOR, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_DATE, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_SHA, QHeaderView.ResizeMode.ResizeToContents)

        self._table.clicked.connect(self._on_row_clicked)
        self._table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._table.customContextMenuRequested.connect(self._on_context_menu)
        layout.addWidget(self._table)

    @property
    def model(self) -> CommitLogModel:
        return self._model

    def set_commits(self, commits: list[CommitInfo], has_more: bool = False):
        """Set the commit list."""
        self._model.set_commits(commits, has_more)
        self._header_label.setText(f"Commit History ({len(commits)} commits)")

    @Slot()
    def _on_row_clicked(self, index):
        commit = self._model.commit_at(index.row())
        if commit:
            self.commit_selected.emit(commit)

    @Slot()
    def _on_context_menu(self, pos):
        index = self._table.indexAt(pos)
        if not index.isValid():
            return
        commit = self._model.commit_at(index.row())
        if not commit:
            return

        menu = QMenu(self)

        cherry_action = menu.addAction(f"Cherry-pick '{commit.short_oid}'")
        cherry_action.triggered.connect(
            lambda: self.cherry_pick_requested.emit(commit.oid)
        )

        menu.exec(self._table.mapToGlobal(pos))
