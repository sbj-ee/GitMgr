"""Branch comparison view — shows commits unique to each branch."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSplitter,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.datatypes import CommitInfo
from gitmgr.models.commit_log_model import (
    COL_AUTHOR,
    COL_DATE,
    COL_GRAPH,
    COL_SHA,
    CommitLogModel,
    CommitLogRole,
)
from gitmgr.utils.constants import apply_compact_layout


class BranchComparisonView(QWidget):
    """Compare two branches: show commits unique to each.

    Signals:
        compare_requested(str, str): two branch names
        commit_selected(CommitInfo): for viewing details
    """

    compare_requested = Signal(str, str)
    commit_selected = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        apply_compact_layout(layout)

        # Branch selector row
        selector = QHBoxLayout()
        selector.addWidget(QLabel("Branch A:"))
        self._combo_a = QComboBox()
        self._combo_a.setMinimumWidth(160)
        selector.addWidget(self._combo_a)

        selector.addWidget(QLabel("Branch B:"))
        self._combo_b = QComboBox()
        self._combo_b.setMinimumWidth(160)
        selector.addWidget(self._combo_b)

        self._compare_btn = QPushButton("Compare")
        self._compare_btn.clicked.connect(self._on_compare)
        selector.addWidget(self._compare_btn)
        selector.addStretch()
        layout.addLayout(selector)

        # Summary label
        self._summary_label = QLabel("")
        self._summary_label.setStyleSheet("font-weight: bold; padding: 4px 0;")
        layout.addWidget(self._summary_label)

        # Splitter with two tables
        splitter = QSplitter(Qt.Orientation.Vertical)

        # Top: commits in A not in B
        top_widget = QWidget()
        top_layout = QVBoxLayout(top_widget)
        top_layout.setContentsMargins(0, 0, 0, 0)
        self._label_a = QLabel("Commits in A not in B")
        self._label_a.setStyleSheet("font-weight: bold;")
        top_layout.addWidget(self._label_a)
        self._table_a = QTableView()
        self._model_a = CommitLogModel()
        self._table_a.setModel(self._model_a)
        self._table_a.setSelectionBehavior(
            QTableView.SelectionBehavior.SelectRows
        )
        self._table_a.setSelectionMode(
            QTableView.SelectionMode.SingleSelection
        )
        self._table_a.verticalHeader().setVisible(False)
        self._table_a.horizontalHeader().setStretchLastSection(True)
        self._table_a.clicked.connect(self._on_table_a_clicked)
        top_layout.addWidget(self._table_a)
        splitter.addWidget(top_widget)

        # Bottom: commits in B not in A
        bottom_widget = QWidget()
        bottom_layout = QVBoxLayout(bottom_widget)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        self._label_b = QLabel("Commits in B not in A")
        self._label_b.setStyleSheet("font-weight: bold;")
        bottom_layout.addWidget(self._label_b)
        self._table_b = QTableView()
        self._model_b = CommitLogModel()
        self._table_b.setModel(self._model_b)
        self._table_b.setSelectionBehavior(
            QTableView.SelectionBehavior.SelectRows
        )
        self._table_b.setSelectionMode(
            QTableView.SelectionMode.SingleSelection
        )
        self._table_b.verticalHeader().setVisible(False)
        self._table_b.horizontalHeader().setStretchLastSection(True)
        self._table_b.clicked.connect(self._on_table_b_clicked)
        bottom_layout.addWidget(self._table_b)
        splitter.addWidget(bottom_widget)

        splitter.setHandleWidth(3)
        splitter.setSizes([240, 240])
        layout.addWidget(splitter)

        self._configure_columns(self._table_a)
        self._configure_columns(self._table_b)

    def _configure_columns(self, table: QTableView):
        header = table.horizontalHeader()
        header.setSectionResizeMode(COL_GRAPH, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(
            COL_AUTHOR, QHeaderView.ResizeMode.ResizeToContents
        )
        header.setSectionResizeMode(
            COL_DATE, QHeaderView.ResizeMode.ResizeToContents
        )
        header.setSectionResizeMode(
            COL_SHA, QHeaderView.ResizeMode.ResizeToContents
        )

    def set_branches(self, branch_names: list[str]):
        """Populate branch combo boxes."""
        self._combo_a.clear()
        self._combo_b.clear()
        for name in branch_names:
            self._combo_a.addItem(name)
            self._combo_b.addItem(name)

    def pre_select(self, branch_a: str, branch_b: str):
        """Pre-select branches in the combo boxes."""
        idx_a = self._combo_a.findText(branch_a)
        if idx_a >= 0:
            self._combo_a.setCurrentIndex(idx_a)
        idx_b = self._combo_b.findText(branch_b)
        if idx_b >= 0:
            self._combo_b.setCurrentIndex(idx_b)

    def show_results(
        self,
        branch_a: str,
        branch_b: str,
        commits_a: list[CommitInfo],
        commits_b: list[CommitInfo],
    ):
        """Display comparison results."""
        self._label_a.setText(
            f"Commits in '{branch_a}' not in '{branch_b}' ({len(commits_a)})"
        )
        self._label_b.setText(
            f"Commits in '{branch_b}' not in '{branch_a}' ({len(commits_b)})"
        )

        self._model_a.set_commits(commits_a)
        self._model_b.set_commits(commits_b)

        ahead = len(commits_a)
        behind = len(commits_b)
        self._summary_label.setText(
            f"'{branch_a}' is {ahead} commit(s) ahead, "
            f"{behind} commit(s) behind '{branch_b}'"
        )

    @Slot()
    def _on_compare(self):
        a = self._combo_a.currentText()
        b = self._combo_b.currentText()
        if a and b:
            self.compare_requested.emit(a, b)

    @Slot()
    def _on_table_a_clicked(self, index):
        commit = self._model_a.data(index, CommitLogRole.CommitInfoRole)
        if commit:
            self.commit_selected.emit(commit)

    @Slot()
    def _on_table_b_clicked(self, index):
        commit = self._model_b.data(index, CommitLogRole.CommitInfoRole)
        if commit:
            self.commit_selected.emit(commit)
