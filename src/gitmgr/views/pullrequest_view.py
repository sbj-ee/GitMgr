"""Pull request list view."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.datatypes import PullRequestInfo


class PullRequestListView(QWidget):
    """Displays a list of pull requests with filter and create controls.

    Signals:
        pr_selected(object): A PullRequestInfo was double-clicked.
        create_pr_requested(): User wants to create a new PR.
        refresh_requested(str): Refresh with the given state filter.
    """

    pr_selected = Signal(object)
    create_pr_requested = Signal()
    refresh_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._prs: list[PullRequestInfo] = []
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        # Toolbar
        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("Pull Requests"))
        toolbar.addStretch()

        self._state_combo = QComboBox()
        self._state_combo.addItems(["Open", "Closed", "Merged", "All"])
        self._state_combo.currentTextChanged.connect(self._on_state_changed)
        toolbar.addWidget(self._state_combo)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(
            lambda: self.refresh_requested.emit(
                self._state_combo.currentText().lower()
            )
        )
        toolbar.addWidget(refresh_btn)

        create_btn = QPushButton("Create PR")
        create_btn.clicked.connect(self.create_pr_requested.emit)
        toolbar.addWidget(create_btn)

        layout.addLayout(toolbar)

        # Table
        self._table = QTableWidget()
        self._table.setColumnCount(5)
        self._table.setHorizontalHeaderLabels(
            ["#", "Title", "Author", "Base", "Status"]
        )
        self._table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self._table.setSelectionMode(
            QTableWidget.SelectionMode.SingleSelection
        )
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        self._table.verticalHeader().hide()
        self._table.doubleClicked.connect(self._on_double_click)
        layout.addWidget(self._table)

        # Unavailable message (hidden by default)
        self._unavailable_label = QLabel()
        self._unavailable_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._unavailable_label.setWordWrap(True)
        self._unavailable_label.hide()
        layout.addWidget(self._unavailable_label)

    def refresh(self, prs: list[PullRequestInfo]):
        """Update the table with new PR data."""
        self._prs = prs
        self._table.setRowCount(len(prs))
        self._table.show()
        self._unavailable_label.hide()

        for row, pr in enumerate(prs):
            self._table.setItem(row, 0, QTableWidgetItem(str(pr.number)))
            title = pr.title
            if pr.is_draft:
                title = f"[Draft] {title}"
            self._table.setItem(row, 1, QTableWidgetItem(title))
            self._table.setItem(row, 2, QTableWidgetItem(pr.author))
            self._table.setItem(row, 3, QTableWidgetItem(pr.base_branch))
            self._table.setItem(row, 4, QTableWidgetItem(pr.state))

    def show_unavailable(self, reason: str):
        """Show a message when PRs are not available."""
        self._table.hide()
        self._unavailable_label.setText(reason)
        self._unavailable_label.show()

    @Slot(str)
    def _on_state_changed(self, text: str):
        self.refresh_requested.emit(text.lower())

    @Slot()
    def _on_double_click(self):
        row = self._table.currentRow()
        if 0 <= row < len(self._prs):
            self.pr_selected.emit(self._prs[row])
