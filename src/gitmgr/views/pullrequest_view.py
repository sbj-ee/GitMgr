"""Pull request list and detail views."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.datatypes import PullRequestDetails, PullRequestInfo
from gitmgr.views.pullrequest_detail_view import PullRequestDetailPanel
from gitmgr.utils.constants import apply_compact_layout


class PullRequestListView(QWidget):
    """Table of pull requests with filter and create controls."""

    pr_selected = Signal(object)
    open_in_browser_requested = Signal(object)
    create_pr_requested = Signal()
    refresh_requested = Signal(str)
    setup_github_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._prs: list[PullRequestInfo] = []
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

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
        self._table.itemSelectionChanged.connect(self._on_selection_changed)
        self._table.doubleClicked.connect(self._on_double_click)
        layout.addWidget(self._table)

        self._unavailable_label = QLabel()
        self._unavailable_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._unavailable_label.setWordWrap(True)
        self._unavailable_label.hide()
        layout.addWidget(self._unavailable_label)

        self._setup_github_btn = QPushButton("Set Up GitHub Connection")
        self._setup_github_btn.hide()
        self._setup_github_btn.clicked.connect(self.setup_github_requested.emit)
        layout.addWidget(self._setup_github_btn, alignment=Qt.AlignmentFlag.AlignHCenter)

    @property
    def current_state_filter(self) -> str:
        return self._state_combo.currentText().lower()

    def refresh(
        self,
        prs: list[PullRequestInfo],
        select_number: int | None = None,
    ):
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

        if not prs:
            self._table.clearSelection()
            return

        select_row = 0
        if select_number is not None:
            for row, pr in enumerate(prs):
                if pr.number == select_number:
                    select_row = row
                    break
        self._table.selectRow(select_row)

    def show_unavailable(self, reason: str, show_setup: bool = False):
        """Show a message when PRs are not available."""
        self._table.hide()
        self._unavailable_label.setText(reason)
        self._unavailable_label.show()
        self._setup_github_btn.setVisible(show_setup)

    @Slot(str)
    def _on_state_changed(self, text: str):
        self.refresh_requested.emit(text.lower())

    @Slot()
    def _on_selection_changed(self):
        row = self._table.currentRow()
        if 0 <= row < len(self._prs):
            self.pr_selected.emit(self._prs[row])

    @Slot()
    def _on_double_click(self):
        row = self._table.currentRow()
        if 0 <= row < len(self._prs):
            self.open_in_browser_requested.emit(self._prs[row])


class PullRequestView(QWidget):
    """Master-detail pull request view with in-app review and merge."""

    create_pr_requested = Signal()
    refresh_requested = Signal(str)
    pr_selected = Signal(object)
    merge_requested = Signal(int, str, bool)
    close_requested = Signal(int)
    reopen_requested = Signal(int)
    comment_requested = Signal(int, str)
    review_requested = Signal(int, str, str)
    open_in_browser_requested = Signal(str)
    reload_detail_requested = Signal(int)
    setup_github_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        apply_compact_layout(layout)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(3)
        self._list = PullRequestListView()
        self._detail = PullRequestDetailPanel()
        splitter.addWidget(self._list)
        splitter.addWidget(self._detail)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes([280, 420])
        layout.addWidget(splitter)

        self._list.create_pr_requested.connect(self.create_pr_requested)
        self._list.refresh_requested.connect(self.refresh_requested)
        self._list.pr_selected.connect(self._on_pr_selected)
        self._list.open_in_browser_requested.connect(
            lambda pr: self.open_in_browser_requested.emit(pr.url)
        )
        self._list.setup_github_requested.connect(self.setup_github_requested)

        self._detail.merge_requested.connect(self.merge_requested)
        self._detail.close_requested.connect(self.close_requested)
        self._detail.reopen_requested.connect(self.reopen_requested)
        self._detail.comment_requested.connect(self.comment_requested)
        self._detail.review_requested.connect(self.review_requested)
        self._detail.open_in_browser_requested.connect(
            self.open_in_browser_requested
        )
        self._detail.reload_requested.connect(self.reload_detail_requested)

    def refresh(
        self,
        prs: list[PullRequestInfo],
        select_number: int | None = None,
    ):
        """Update the PR list."""
        self._list.refresh(prs, select_number=select_number)
        if not prs:
            self._detail.clear()

    def show_unavailable(self, reason: str, show_setup: bool = False):
        """Show a message when PRs are not available."""
        self._list.show_unavailable(reason, show_setup=show_setup)
        self._detail.clear()

    def show_loading(self, pr: PullRequestInfo):
        """Show loading state in the detail panel."""
        self._detail.show_loading(pr)

    def show_details(self, details: PullRequestDetails):
        """Show full PR details."""
        self._detail.show_details(details)

    def show_detail_error(self, message: str):
        """Show a detail-panel error."""
        self._detail.show_error(message)

    @property
    def current_state_filter(self) -> str:
        return self._list.current_state_filter

    @Slot(object)
    def _on_pr_selected(self, pr: PullRequestInfo):
        self.pr_selected.emit(pr)
        self._detail.show_loading(pr)
