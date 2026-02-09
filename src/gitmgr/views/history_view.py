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

from gitmgr.core.datatypes import CommitInfo, RefLabel
from gitmgr.core.graph_builder import GraphBuilder
from gitmgr.delegates.graph_delegate import GraphDelegate
from gitmgr.models.commit_log_model import (
    COL_AUTHOR,
    COL_DATE,
    COL_GRAPH,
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
    export_patch_requested = Signal(str)  # commit OID
    browse_commit_requested = Signal(str)  # commit OID
    file_history_requested = Signal(str)  # file path (from commit detail)
    checkout_file_requested = Signal(str)  # commit OID
    export_zip_requested = Signal(str)  # commit OID

    def __init__(self, parent=None):
        super().__init__(parent)
        self._file_filter: str | None = None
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

        # Column sizing — all interactive, description absorbs remaining space
        header = self._table.horizontalHeader()
        header.setStretchLastSection(False)
        for col in range(header.count()):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
        header.resizeSection(COL_AUTHOR, 140)
        header.resizeSection(COL_DATE, 140)
        header.resizeSection(COL_SHA, 80)
        self._stretch_description_column()

        # Graph delegate for painting the DAG lane visualization
        self._graph_delegate = GraphDelegate(parent=self)
        self._table.setItemDelegateForColumn(COL_GRAPH, self._graph_delegate)

        self._table.clicked.connect(self._on_row_clicked)
        self._table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._table.customContextMenuRequested.connect(self._on_context_menu)
        layout.addWidget(self._table)

    @property
    def model(self) -> CommitLogModel:
        return self._model

    def set_commits(
        self,
        commits: list[CommitInfo],
        has_more: bool = False,
        ref_map: dict[str, list[RefLabel]] | None = None,
    ):
        """Set the commit list."""
        self._model.set_commits(commits, has_more)
        self._header_label.setText(f"Commit History ({len(commits)} commits)")

        # Build and set graph nodes for the delegate
        graph_nodes = GraphBuilder().build_graph(commits, ref_map=ref_map)
        self._graph_delegate.set_graph_nodes(graph_nodes)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._stretch_description_column()

    def _stretch_description_column(self):
        """Give the Description column all remaining horizontal space."""
        header = self._table.horizontalHeader()
        total = self._table.viewport().width()
        used = sum(
            header.sectionSize(c)
            for c in range(header.count())
            if c != COL_GRAPH
        )
        desc_width = max(total - used, 200)
        header.resizeSection(COL_GRAPH, desc_width)

    def select_commit_by_oid(self, oid: str) -> bool:
        """Select and scroll to a commit by its OID. Returns True if found."""
        for row, commit in enumerate(self._model.commits()):
            if commit.oid == oid:
                index = self._model.index(row, 0)
                self._table.selectRow(row)
                self._table.scrollTo(index)
                self.commit_selected.emit(commit)
                return True
        return False

    @property
    def file_filter(self) -> str | None:
        return self._file_filter

    def set_file_filter(self, path: str | None):
        """Filter display to show only commits affecting this file, or clear."""
        self._file_filter = path
        if path:
            self._header_label.setText(f"History: {path}")
        else:
            self._header_label.setText("Commit History")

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

        menu.addSeparator()

        patch_action = menu.addAction("Export as Patch...")
        patch_action.triggered.connect(
            lambda: self.export_patch_requested.emit(commit.oid)
        )

        browse_action = menu.addAction("Browse Files at This Commit")
        browse_action.triggered.connect(
            lambda: self.browse_commit_requested.emit(commit.oid)
        )

        menu.addSeparator()

        checkout_action = menu.addAction("Checkout File from This Commit...")
        checkout_action.triggered.connect(
            lambda: self.checkout_file_requested.emit(commit.oid)
        )

        export_zip_action = menu.addAction("Export as ZIP Archive...")
        export_zip_action.triggered.connect(
            lambda: self.export_zip_requested.emit(commit.oid)
        )

        menu.exec(self._table.mapToGlobal(pos))
