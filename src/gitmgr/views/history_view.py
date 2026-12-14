"""Commit history view with table and graph column."""

from __future__ import annotations

from PySide6.QtCore import QSortFilterProxyModel, QTimer, Qt, Signal, Slot
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.datatypes import CommitInfo, RefLabel
from gitmgr.core.graph_builder import GraphBuilder
from gitmgr.core.remote_url_parser import WebRepoInfo, commit_url, hosting_label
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
    revert_requested = Signal(str)  # commit OID
    reset_requested = Signal(str, str)  # commit OID, mode (soft/mixed/hard)
    compare_commits_requested = Signal(str, str)  # oid_a, oid_b
    pickaxe_requested = Signal(str)  # search text
    filter_cleared = Signal()  # file filter cleared
    create_branch_requested = Signal(str)  # commit OID
    create_tag_requested = Signal(str)  # commit OID
    load_more_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._file_filter: str | None = None
        self._all_commits: list[CommitInfo] = []
        self._ref_map: dict[str, list[RefLabel]] | None = None
        self._web_repo_info: WebRepoInfo | None = None
        self._loading_more = False
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._header_label = QLabel("Commit History")
        self._header_label.setStyleSheet("font-weight: bold; padding: 4px;")
        layout.addWidget(self._header_label)

        # Inline filter bar (hidden by default)
        self._filter_bar = QWidget()
        filter_layout = QHBoxLayout(self._filter_bar)
        filter_layout.setContentsMargins(4, 2, 4, 2)
        self._filter_input = QLineEdit()
        self._filter_input.setPlaceholderText("Filter by message, author, or SHA...")
        self._filter_input.setClearButtonEnabled(True)
        self._filter_input.textChanged.connect(self._on_filter_text_changed)
        filter_layout.addWidget(self._filter_input)
        self._filter_count = QLabel("")
        self._filter_count.setStyleSheet("color: #6a737d; font-size: 11px;")
        filter_layout.addWidget(self._filter_count)
        self._pickaxe_btn = QPushButton("Pickaxe")
        self._pickaxe_btn.setFixedHeight(22)
        self._pickaxe_btn.setStyleSheet("font-size: 11px; padding: 0 6px;")
        self._pickaxe_btn.setToolTip("Search for commits that added/removed text")
        self._pickaxe_btn.clicked.connect(self._on_pickaxe)
        filter_layout.addWidget(self._pickaxe_btn)
        close_btn = QPushButton("X")
        close_btn.setFixedWidth(24)
        close_btn.setFixedHeight(22)
        close_btn.clicked.connect(self.hide_filter)
        filter_layout.addWidget(close_btn)
        self._filter_bar.hide()
        layout.addWidget(self._filter_bar)

        # Debounce timer for filter
        self._filter_timer = QTimer()
        self._filter_timer.setSingleShot(True)
        self._filter_timer.setInterval(200)
        self._filter_timer.timeout.connect(self._apply_filter)

        self._model = CommitLogModel(self)
        self._table = QTableView()
        self._table.setObjectName("historyTable")
        self._table.setModel(self._model)
        self._table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self._table.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self._table.setAlternatingRowColors(True)
        self._table.verticalHeader().setVisible(False)
        self._table.setShowGrid(False)

        # Column sizing: Description stretches to fill the view; the
        # others are user-resizable and sized to fit their typical content,
        # so nothing needs a horizontal scrollbar.
        header = self._table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(40)
        for col in range(header.count()):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(COL_GRAPH, QHeaderView.ResizeMode.Stretch)
        for col, width in self._default_column_widths().items():
            header.resizeSection(col, width)
        self._table.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self._table.setTextElideMode(Qt.TextElideMode.ElideRight)

        # Graph delegate for painting the DAG lane visualization
        self._graph_delegate = GraphDelegate(parent=self)
        self._table.setItemDelegateForColumn(COL_GRAPH, self._graph_delegate)

        self._table.clicked.connect(self._on_row_clicked)
        # Keyboard navigation (and programmatic selection) changes the
        # selection without a click; follow it too.
        self._table.selectionModel().selectionChanged.connect(
            self._on_selection_changed
        )
        self._table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._table.customContextMenuRequested.connect(self._on_context_menu)
        layout.addWidget(self._table)

        self._loading_label = QLabel("")
        self._loading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._loading_label.setStyleSheet("color: #6a737d; font-size: 11px;")
        self._loading_label.hide()
        layout.addWidget(self._loading_label)

        self._table.verticalScrollBar().valueChanged.connect(self._maybe_load_more)

    def _maybe_load_more(self, value: int):
        """Request the next history page when scrolled near the bottom."""
        if self._loading_more or not self._model.canFetchMore():
            return
        bar = self._table.verticalScrollBar()
        if bar.maximum() <= 0 or value >= bar.maximum() - 8:
            self._loading_more = True
            self._loading_label.setText("Loading more commits...")
            self._loading_label.show()
            self.load_more_requested.emit()

    def set_web_repo_info(self, info: WebRepoInfo | None):
        """Set web repo info for 'Open on GitHub' context menu items."""
        self._web_repo_info = info

    @property
    def model(self) -> CommitLogModel:
        return self._model

    def set_commits(
        self,
        commits: list[CommitInfo],
        has_more: bool = False,
        ref_map: dict[str, list[RefLabel]] | None = None,
    ):
        """Set the initial commit list."""
        self._all_commits = list(commits)
        self._loading_more = False
        self._loading_label.hide()
        if ref_map is not None:
            self._ref_map = ref_map
        self._model.set_commits(commits, has_more)
        self._update_header_count()
        self._rebuild_graph()

    def append_commits(
        self,
        commits: list[CommitInfo],
        has_more: bool = False,
        ref_map: dict[str, list[RefLabel]] | None = None,
    ):
        """Append another page of commits."""
        if not commits:
            self._model.set_has_more(has_more)
            self._loading_more = False
            self._loading_label.hide()
            return
        self._all_commits.extend(commits)
        if ref_map is not None:
            self._ref_map = ref_map
        self._model.append_commits(commits, has_more)
        self._loading_more = False
        self._loading_label.hide()
        self._update_header_count()
        self._rebuild_graph()

    def _update_header_count(self):
        count = len(self._all_commits)
        if self._file_filter:
            base = f"History — {self._file_filter}"
        else:
            base = "Commit History"
        suffix = f" ({count}+ commits)" if self._model.canFetchMore() else f" ({count} commits)"
        self._header_label.setText(base + suffix)

    def _rebuild_graph(self):
        graph_nodes = GraphBuilder().build_graph(
            self._model.commits(), ref_map=self._ref_map
        )
        self._graph_delegate.set_graph_nodes(graph_nodes)

    def reset_loading_state(self):
        """Clear the loading-more indicator after an error."""
        self._loading_more = False
        self._loading_label.hide()

    def _default_column_widths(self) -> dict[int, int]:
        """Initial widths for the fixed columns, from the table font."""
        fm = self._table.fontMetrics()
        pad = 20  # cell margins + a little air
        return {
            COL_AUTHOR: fm.horizontalAdvance("M" * 13) + pad,
            # Widest relative/short date form, e.g. "Sep 30, 2026".
            COL_DATE: max(
                fm.horizontalAdvance("Sep 30, 2026"),
                fm.horizontalAdvance("59 minutes ago"),
            ) + pad,
            COL_SHA: fm.horizontalAdvance("0000000") + pad,
        }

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
            self._update_header_count()
            self._header_label.setStyleSheet(
                "font-weight: bold; padding: 4px; "
                "background-color: #fff3cd; color: #856404;"
            )
            if not hasattr(self, "_clear_filter_btn"):
                self._clear_filter_btn = QPushButton("Clear Filter")
                self._clear_filter_btn.setFixedHeight(24)
                self._clear_filter_btn.setStyleSheet("font-size: 11px;")
                self._clear_filter_btn.clicked.connect(self._on_clear_file_filter)
                self.layout().insertWidget(1, self._clear_filter_btn)
            self._clear_filter_btn.show()
        else:
            self._update_header_count()
            self._header_label.setStyleSheet("font-weight: bold; padding: 4px;")
            if hasattr(self, "_clear_filter_btn"):
                self._clear_filter_btn.hide()

    def _on_clear_file_filter(self):
        """Clear file filter and signal to reload full history."""
        self.set_file_filter(None)
        self.filter_cleared.emit()

    @Slot()
    def _on_selection_changed(self, *_):
        selected = self._table.selectionModel().selectedRows()
        if len(selected) == 1:
            commit = self._model.commit_at(selected[0].row())
            if commit:
                self.commit_selected.emit(commit)

    def _on_row_clicked(self, index):
        selected = self._table.selectionModel().selectedRows()
        if len(selected) == 1:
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

        selected_rows = self._table.selectionModel().selectedRows()
        menu = QMenu(self)

        # Compare two commits (when exactly 2 selected)
        if len(selected_rows) == 2:
            commits = []
            for sel in selected_rows:
                c = self._model.commit_at(sel.row())
                if c:
                    commits.append(c)
            if len(commits) == 2:
                compare_action = menu.addAction("Compare Selected Commits")
                compare_action.triggered.connect(
                    lambda: self.compare_commits_requested.emit(
                        commits[0].oid, commits[1].oid
                    )
                )
                menu.addSeparator()

        cherry_action = menu.addAction(f"Cherry-pick '{commit.short_oid}'")
        cherry_action.triggered.connect(
            lambda: self.cherry_pick_requested.emit(commit.oid)
        )

        revert_action = menu.addAction(f"Revert '{commit.short_oid}'")
        revert_action.triggered.connect(
            lambda: self.revert_requested.emit(commit.oid)
        )

        menu.addSeparator()

        # Reset submenu
        reset_menu = menu.addMenu("Reset to This Commit")
        for mode in ("soft", "mixed", "hard"):
            action = reset_menu.addAction(mode.capitalize())
            action.triggered.connect(
                lambda checked=False, m=mode: self.reset_requested.emit(commit.oid, m)
            )

        menu.addSeparator()

        branch_action = menu.addAction("Create Branch Here...")
        branch_action.triggered.connect(
            lambda: self.create_branch_requested.emit(commit.oid)
        )

        tag_action = menu.addAction("Create Tag Here...")
        tag_action.triggered.connect(
            lambda: self.create_tag_requested.emit(commit.oid)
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

        menu.addSeparator()
        copy_sha_action = menu.addAction("Copy SHA")
        copy_sha_action.triggered.connect(
            lambda: QApplication.clipboard().setText(commit.oid)
        )
        copy_msg_action = menu.addAction("Copy Commit Message")
        copy_msg_action.triggered.connect(
            lambda: QApplication.clipboard().setText(commit.message.strip())
        )

        # Open on GitHub/GitLab/Bitbucket
        if self._web_repo_info:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices

            label = hosting_label(self._web_repo_info.host)
            menu.addSeparator()
            web_action = menu.addAction(f"Open on {label}")
            url = commit_url(self._web_repo_info.base_url, commit.oid)
            web_action.triggered.connect(
                lambda: QDesktopServices.openUrl(QUrl(url))
            )

        menu.exec(self._table.mapToGlobal(pos))

    def show_filter(self):
        """Show the inline filter bar and focus the input."""
        self._filter_bar.show()
        self._filter_input.setFocus()

    def hide_filter(self):
        """Hide the filter bar and clear the filter."""
        self._filter_bar.hide()
        self._filter_input.clear()
        self._filter_count.setText("")
        if self._all_commits:
            self._model.set_commits(self._all_commits, False)
            self._header_label.setText(
                f"Commit History ({len(self._all_commits)} commits)"
            )

    @Slot(str)
    def _on_filter_text_changed(self, text: str):
        """Start debounce timer on filter text change."""
        self._filter_timer.start()

    def _apply_filter(self):
        """Apply the current filter text to the commit list."""
        query = self._filter_input.text().strip().lower()
        if not query:
            self._model.set_commits(self._all_commits, False)
            self._filter_count.setText("")
            self._header_label.setText(
                f"Commit History ({len(self._all_commits)} commits)"
            )
            return

        filtered = []
        for commit in self._all_commits:
            if (
                query in commit.message.lower()
                or query in commit.author_name.lower()
                or query in commit.author_email.lower()
                or query in commit.oid.lower()
            ):
                filtered.append(commit)

        self._model.set_commits(filtered, False)
        self._filter_count.setText(
            f"Showing {len(filtered)} of {len(self._all_commits)} commits"
        )
        self._header_label.setText(
            f"Commit History ({len(filtered)} of {len(self._all_commits)})"
        )

    def _on_pickaxe(self):
        """Show pickaxe search dialog."""
        text, ok = QInputDialog.getText(
            self, "Pickaxe Search", "Text added or removed:"
        )
        if ok and text.strip():
            self.pickaxe_requested.emit(text.strip())
