"""Conflict resolution view with a guided merge-conflict wizard."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from gitmgr.utils.constants import apply_compact_layout, mono_font as make_mono_font
from gitmgr.utils.theme import get_theme_colors


class ConflictView(QWidget):
    """Guided wizard for resolving merge conflicts file by file.

    Signals:
        conflict_resolved(str, bytes): File path and resolved content.
        merge_aborted(): User wants to abort the merge.
        merge_completed(): All conflicts resolved, user wants to commit.
    """

    conflict_resolved = Signal(str, bytes)
    merge_aborted = Signal()
    merge_completed = Signal()
    external_merge_requested = Signal(str)
    resolve_all_ours_requested = Signal()
    resolve_all_theirs_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("conflictWizard")
        self._conflicts: list[dict] = []
        self._ordered_paths: list[str] = []
        self._current_path: str | None = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        apply_compact_layout(layout)

        self._header_label = QLabel("Merge Conflict Resolution")
        self._header_label.setObjectName("conflictWizardHeader")
        layout.addWidget(self._header_label)

        self._progress_bar = QProgressBar()
        self._progress_bar.setObjectName("conflictProgressBar")
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setTextVisible(True)
        layout.addWidget(self._progress_bar)

        self._step_label = QLabel("Select a conflicting file to begin.")
        self._step_label.setObjectName("conflictStepLabel")
        self._step_label.setWordWrap(True)
        layout.addWidget(self._step_label)

        nav_row = QHBoxLayout()
        self._prev_btn = QPushButton("Previous File")
        self._prev_btn.clicked.connect(self._go_previous_file)
        nav_row.addWidget(self._prev_btn)

        self._next_btn = QPushButton("Next File")
        self._next_btn.clicked.connect(self._go_next_file)
        nav_row.addWidget(self._next_btn)
        nav_row.addStretch()

        self._use_ours_btn = QPushButton("Use Ours")
        self._use_ours_btn.clicked.connect(self._resolve_with_ours)
        nav_row.addWidget(self._use_ours_btn)

        self._use_theirs_btn = QPushButton("Use Theirs")
        self._use_theirs_btn.clicked.connect(self._resolve_with_theirs)
        nav_row.addWidget(self._use_theirs_btn)

        self._resolve_btn = QPushButton("Mark Resolved")
        self._resolve_btn.setEnabled(False)
        self._resolve_btn.clicked.connect(self._on_resolve)
        nav_row.addWidget(self._resolve_btn)

        self._external_merge_btn = QPushButton("Open in Merge Tool")
        self._external_merge_btn.setEnabled(False)
        self._external_merge_btn.clicked.connect(self._on_external_merge)
        nav_row.addWidget(self._external_merge_btn)
        layout.addLayout(nav_row)

        batch_row = QHBoxLayout()
        self._use_ours_all_btn = QPushButton("Use Ours for All")
        self._use_ours_all_btn.clicked.connect(self.resolve_all_ours_requested)
        batch_row.addWidget(self._use_ours_all_btn)

        self._use_theirs_all_btn = QPushButton("Use Theirs for All")
        self._use_theirs_all_btn.clicked.connect(self.resolve_all_theirs_requested)
        batch_row.addWidget(self._use_theirs_all_btn)
        batch_row.addStretch()

        self._abort_btn = QPushButton("Abort Merge")
        self._abort_btn.setObjectName("conflictAbortBtn")
        self._abort_btn.clicked.connect(self.merge_aborted)
        batch_row.addWidget(self._abort_btn)

        self._commit_btn = QPushButton("Complete Merge")
        self._commit_btn.setObjectName("conflictCompleteBtn")
        self._commit_btn.setEnabled(False)
        self._commit_btn.clicked.connect(self.merge_completed)
        batch_row.addWidget(self._commit_btn)
        layout.addLayout(batch_row)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(3)

        file_widget = QWidget()
        file_widget.setObjectName("conflictFilePanel")
        file_layout = QVBoxLayout(file_widget)
        file_layout.setContentsMargins(0, 0, 0, 0)
        file_header = QLabel("Conflicting Files")
        file_header.setObjectName("conflictFileHeader")
        file_layout.addWidget(file_header)
        self._file_list = QListWidget()
        self._file_list.setObjectName("conflictFileList")
        self._file_list.currentItemChanged.connect(self._on_file_selected)
        file_layout.addWidget(self._file_list)
        splitter.addWidget(file_widget)

        editor_widget = QWidget()
        editor_layout = QVBoxLayout(editor_widget)
        editor_layout.setContentsMargins(0, 0, 0, 0)

        strategy_row = QHBoxLayout()
        strategy_row.addWidget(QLabel("Resolve with:"))
        self._strategy_combo = QComboBox()
        self._strategy_combo.addItems(["Manual Edit", "Accept Ours", "Accept Theirs"])
        self._strategy_combo.currentIndexChanged.connect(self._on_strategy_changed)
        strategy_row.addWidget(self._strategy_combo)
        strategy_row.addStretch()
        editor_layout.addLayout(strategy_row)

        pane_splitter = QSplitter(Qt.Orientation.Horizontal)
        pane_splitter.setHandleWidth(3)
        mono = make_mono_font()

        base_widget = QWidget()
        base_layout = QVBoxLayout(base_widget)
        base_layout.setContentsMargins(0, 0, 0, 0)
        self._base_header = QLabel("Base (common ancestor)")
        self._base_header.setObjectName("conflictBaseHeader")
        base_layout.addWidget(self._base_header)
        self._base_editor = QPlainTextEdit()
        self._base_editor.setReadOnly(True)
        self._base_editor.setFont(mono)
        base_layout.addWidget(self._base_editor)
        pane_splitter.addWidget(base_widget)

        ours_widget = QWidget()
        ours_layout = QVBoxLayout(ours_widget)
        ours_layout.setContentsMargins(0, 0, 0, 0)
        self._ours_header = QLabel("Ours (current branch)")
        self._ours_header.setObjectName("conflictOursHeader")
        ours_layout.addWidget(self._ours_header)
        self._ours_editor = QPlainTextEdit()
        self._ours_editor.setReadOnly(True)
        self._ours_editor.setFont(mono)
        ours_layout.addWidget(self._ours_editor)
        pane_splitter.addWidget(ours_widget)

        result_widget = QWidget()
        result_layout = QVBoxLayout(result_widget)
        result_layout.setContentsMargins(0, 0, 0, 0)
        self._result_header = QLabel("Result")
        self._result_header.setObjectName("conflictResultHeader")
        result_layout.addWidget(self._result_header)
        self._result_editor = QPlainTextEdit()
        self._result_editor.setFont(mono)
        result_layout.addWidget(self._result_editor)
        pane_splitter.addWidget(result_widget)

        theirs_widget = QWidget()
        theirs_layout = QVBoxLayout(theirs_widget)
        theirs_layout.setContentsMargins(0, 0, 0, 0)
        self._theirs_header = QLabel("Theirs (incoming branch)")
        self._theirs_header.setObjectName("conflictTheirsHeader")
        theirs_layout.addWidget(self._theirs_header)
        self._theirs_editor = QPlainTextEdit()
        self._theirs_editor.setReadOnly(True)
        self._theirs_editor.setFont(mono)
        theirs_layout.addWidget(self._theirs_editor)
        pane_splitter.addWidget(theirs_widget)

        pane_splitter.setSizes([220, 240, 280, 240])
        editor_layout.addWidget(pane_splitter)
        splitter.addWidget(editor_widget)
        splitter.setSizes([220, 700])
        layout.addWidget(splitter, stretch=1)

        self._update_wizard_state()

    @property
    def total_conflicts(self) -> int:
        return len(self._ordered_paths)

    @property
    def remaining_conflicts(self) -> int:
        return len(self._conflicts)

    def set_conflicts(self, conflicts: list[dict]):
        """Load conflicting files into the wizard."""
        self._conflicts = list(conflicts)
        self._ordered_paths = [c["path"] for c in conflicts]
        self._file_list.clear()
        self._current_path = None

        for conflict in conflicts:
            item = QListWidgetItem(conflict["path"])
            item.setData(Qt.ItemDataRole.UserRole, conflict["path"])
            self._file_list.addItem(item)

        self._base_editor.clear()
        self._ours_editor.clear()
        self._result_editor.clear()
        self._theirs_editor.clear()
        self._resolve_btn.setEnabled(False)
        self._external_merge_btn.setEnabled(False)
        self._style_file_items()

        if self._file_list.count() > 0:
            self._file_list.setCurrentRow(0)
        self._update_wizard_state()

    def mark_resolved(self, path: str):
        """Remove a resolved file and advance to the next conflict."""
        for i in range(self._file_list.count()):
            item = self._file_list.item(i)
            if item and item.data(Qt.ItemDataRole.UserRole) == path:
                self._file_list.takeItem(i)
                break

        self._conflicts = [c for c in self._conflicts if c["path"] != path]

        if self._current_path == path:
            self._current_path = None
            self._base_editor.clear()
            self._ours_editor.clear()
            self._result_editor.clear()
            self._theirs_editor.clear()
            self._resolve_btn.setEnabled(False)
            self._external_merge_btn.setEnabled(False)

        if self._file_list.count() > 0:
            next_row = min(self._file_list.currentRow(), self._file_list.count() - 1)
            if next_row < 0:
                next_row = 0
            self._file_list.setCurrentRow(next_row)
        self._style_file_items()
        self._update_wizard_state()

    def clear(self):
        """Reset the wizard."""
        self._conflicts = []
        self._ordered_paths = []
        self._current_path = None
        self._file_list.clear()
        self._base_editor.clear()
        self._ours_editor.clear()
        self._result_editor.clear()
        self._theirs_editor.clear()
        self._resolve_btn.setEnabled(False)
        self._external_merge_btn.setEnabled(False)
        self._update_wizard_state()

    def _style_file_items(self):
        """Highlight unresolved files in the conflict list."""
        colors = get_theme_colors()
        pending = colors["warning_fg"]
        for i in range(self._file_list.count()):
            item = self._file_list.item(i)
            if item:
                item.setForeground(pending)

    def _update_progress_style(self, remaining: int, total: int):
        colors = get_theme_colors()
        if total > 0 and remaining == 0:
            chunk = colors["success_fg"].name()
        else:
            chunk = colors["warning_fg"].name()
        self._progress_bar.setStyleSheet(
            f"QProgressBar::chunk {{ background-color: {chunk}; }}"
        )

    def _update_wizard_state(self):
        total = self.total_conflicts
        remaining = self.remaining_conflicts
        resolved = max(total - remaining, 0)
        self._update_progress_style(remaining, total)

        if total == 0:
            self._header_label.setText("Merge Conflict Resolution")
            self._progress_bar.setValue(0)
            self._progress_bar.setFormat("No conflicts loaded")
            self._step_label.setText("Select a conflicting file to begin.")
            self._commit_btn.setEnabled(False)
            self._prev_btn.setEnabled(False)
            self._next_btn.setEnabled(False)
            self._use_ours_btn.setEnabled(False)
            self._use_theirs_btn.setEnabled(False)
            return

        if remaining == 0:
            self._progress_bar.setValue(100)
            self._progress_bar.setFormat("All conflicts resolved")
            self._step_label.setText(
                f"All {total} conflicting file(s) are resolved. "
                "Review the result, then complete the merge."
            )
            self._commit_btn.setEnabled(True)
            self._prev_btn.setEnabled(False)
            self._next_btn.setEnabled(False)
            self._use_ours_btn.setEnabled(False)
            self._use_theirs_btn.setEnabled(False)
            return

        progress = int((resolved / total) * 100) if total else 0
        self._progress_bar.setValue(progress)
        self._progress_bar.setFormat(f"{resolved} of {total} resolved")

        current_index = 0
        if self._current_path and self._current_path in self._ordered_paths:
            current_index = self._ordered_paths.index(self._current_path) + 1

        self._step_label.setText(
            f"Step {current_index} of {total}: {self._current_path or 'Select a file'}"
        )
        self._commit_btn.setEnabled(False)
        self._prev_btn.setEnabled(self._file_list.currentRow() > 0)
        self._next_btn.setEnabled(
            0 <= self._file_list.currentRow() < self._file_list.count() - 1
        )
        has_file = self._current_path is not None
        self._use_ours_btn.setEnabled(has_file)
        self._use_theirs_btn.setEnabled(has_file)

    @Slot(QListWidgetItem, QListWidgetItem)
    def _on_file_selected(self, current, previous):
        if not current:
            self._current_path = None
            self._update_wizard_state()
            return

        path = current.data(Qt.ItemDataRole.UserRole)
        self._current_path = path

        conflict = next((c for c in self._conflicts if c["path"] == path), None)
        if not conflict:
            return

        ancestor = conflict.get("ancestor")
        ours = conflict.get("ours")
        theirs = conflict.get("theirs")
        base_text = (
            ancestor.decode("utf-8", errors="replace") if ancestor else ""
        )
        ours_text = ours.decode("utf-8", errors="replace") if ours else ""
        theirs_text = theirs.decode("utf-8", errors="replace") if theirs else ""

        self._base_editor.setPlainText(base_text)
        self._ours_editor.setPlainText(ours_text)
        self._theirs_editor.setPlainText(theirs_text)
        self._result_editor.setPlainText(ours_text)
        self._strategy_combo.setCurrentIndex(0)
        self._resolve_btn.setEnabled(True)
        self._external_merge_btn.setEnabled(True)
        self._update_wizard_state()

    @Slot(int)
    def _on_strategy_changed(self, index: int):
        if index == 1:
            self._result_editor.setPlainText(self._ours_editor.toPlainText())
        elif index == 2:
            self._result_editor.setPlainText(self._theirs_editor.toPlainText())

    @Slot()
    def _on_resolve(self):
        if not self._current_path:
            return
        content = self._result_editor.toPlainText().encode("utf-8")
        self.conflict_resolved.emit(self._current_path, content)

    @Slot()
    def _resolve_with_ours(self):
        if not self._current_path:
            return
        content = self._ours_editor.toPlainText().encode("utf-8")
        self.conflict_resolved.emit(self._current_path, content)

    @Slot()
    def _resolve_with_theirs(self):
        if not self._current_path:
            return
        content = self._theirs_editor.toPlainText().encode("utf-8")
        self.conflict_resolved.emit(self._current_path, content)

    @Slot()
    def _on_external_merge(self):
        if self._current_path:
            self.external_merge_requested.emit(self._current_path)

    @Slot()
    def _go_previous_file(self):
        row = self._file_list.currentRow()
        if row > 0:
            self._file_list.setCurrentRow(row - 1)

    @Slot()
    def _go_next_file(self):
        row = self._file_list.currentRow()
        if row < self._file_list.count() - 1:
            self._file_list.setCurrentRow(row + 1)
