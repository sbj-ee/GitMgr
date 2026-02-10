"""Conflict resolution view for merge conflicts."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from gitmgr.utils.constants import mono_font as make_mono_font


class ConflictView(QWidget):
    """View for resolving merge conflicts.

    Shows conflicting files, their ours/theirs content, and a
    result editor for manual resolution.

    Signals:
        conflict_resolved(str, bytes): File path and resolved content.
        merge_aborted(): User wants to abort the merge.
        merge_completed(): All conflicts resolved, user wants to commit.
    """

    conflict_resolved = Signal(str, bytes)
    merge_aborted = Signal()
    merge_completed = Signal()
    external_merge_requested = Signal(str)  # file path
    resolve_all_ours_requested = Signal()
    resolve_all_theirs_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._conflicts: list[dict] = []
        self._current_path: str | None = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        # Header with conflict count and action buttons
        header = QHBoxLayout()
        self._header_label = QLabel("Merge Conflicts")
        self._header_label.setStyleSheet("font-weight: bold; font-size: 13px;")
        header.addWidget(self._header_label)
        header.addStretch()

        self._use_ours_all_btn = QPushButton("Use Ours for All")
        self._use_ours_all_btn.clicked.connect(self.resolve_all_ours_requested)
        header.addWidget(self._use_ours_all_btn)

        self._use_theirs_all_btn = QPushButton("Use Theirs for All")
        self._use_theirs_all_btn.clicked.connect(self.resolve_all_theirs_requested)
        header.addWidget(self._use_theirs_all_btn)

        self._abort_btn = QPushButton("Abort Merge")
        self._abort_btn.clicked.connect(self.merge_aborted)
        header.addWidget(self._abort_btn)

        self._commit_btn = QPushButton("Complete Merge")
        self._commit_btn.setEnabled(False)
        self._commit_btn.clicked.connect(self.merge_completed)
        header.addWidget(self._commit_btn)

        layout.addLayout(header)

        # Main splitter: file list on left, editors on right
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # File list
        file_widget = QWidget()
        file_layout = QVBoxLayout(file_widget)
        file_layout.setContentsMargins(0, 0, 0, 0)
        file_layout.addWidget(QLabel("Conflicting Files:"))

        self._file_list = QListWidget()
        self._file_list.currentItemChanged.connect(self._on_file_selected)
        file_layout.addWidget(self._file_list)
        splitter.addWidget(file_widget)

        # Editor area
        editor_widget = QWidget()
        editor_layout = QVBoxLayout(editor_widget)
        editor_layout.setContentsMargins(0, 0, 0, 0)

        # Resolution strategy selector
        strategy_row = QHBoxLayout()
        strategy_row.addWidget(QLabel("Resolve with:"))
        self._strategy_combo = QComboBox()
        self._strategy_combo.addItems(["Manual Edit", "Accept Ours", "Accept Theirs"])
        self._strategy_combo.currentIndexChanged.connect(self._on_strategy_changed)
        strategy_row.addWidget(self._strategy_combo)
        strategy_row.addStretch()

        self._external_merge_btn = QPushButton("Open in Merge Tool")
        self._external_merge_btn.setEnabled(False)
        self._external_merge_btn.clicked.connect(self._on_external_merge)
        strategy_row.addWidget(self._external_merge_btn)

        self._resolve_btn = QPushButton("Mark Resolved")
        self._resolve_btn.setEnabled(False)
        self._resolve_btn.clicked.connect(self._on_resolve)
        strategy_row.addWidget(self._resolve_btn)
        editor_layout.addLayout(strategy_row)

        # Three-pane editor: ours | result | theirs
        pane_splitter = QSplitter(Qt.Orientation.Horizontal)

        mono_font = make_mono_font()

        # Ours pane
        ours_widget = QWidget()
        ours_layout = QVBoxLayout(ours_widget)
        ours_layout.setContentsMargins(0, 0, 0, 0)
        ours_layout.addWidget(QLabel("Ours (current branch):"))
        self._ours_editor = QPlainTextEdit()
        self._ours_editor.setReadOnly(True)
        self._ours_editor.setFont(mono_font)
        ours_layout.addWidget(self._ours_editor)
        pane_splitter.addWidget(ours_widget)

        # Result pane (editable)
        result_widget = QWidget()
        result_layout = QVBoxLayout(result_widget)
        result_layout.setContentsMargins(0, 0, 0, 0)
        result_layout.addWidget(QLabel("Result:"))
        self._result_editor = QPlainTextEdit()
        self._result_editor.setFont(mono_font)
        result_layout.addWidget(self._result_editor)
        pane_splitter.addWidget(result_widget)

        # Theirs pane
        theirs_widget = QWidget()
        theirs_layout = QVBoxLayout(theirs_widget)
        theirs_layout.setContentsMargins(0, 0, 0, 0)
        theirs_layout.addWidget(QLabel("Theirs (incoming branch):"))
        self._theirs_editor = QPlainTextEdit()
        self._theirs_editor.setReadOnly(True)
        self._theirs_editor.setFont(mono_font)
        theirs_layout.addWidget(self._theirs_editor)
        pane_splitter.addWidget(theirs_widget)

        editor_layout.addWidget(pane_splitter)
        splitter.addWidget(editor_widget)

        # Set initial splitter sizes (file list:editor = 200:600)
        splitter.setSizes([200, 600])

        layout.addWidget(splitter)

    def set_conflicts(self, conflicts: list[dict]):
        """Set the list of conflicting files.

        Each dict has keys: path, ancestor (bytes|None), ours (bytes|None),
        theirs (bytes|None).
        """
        self._conflicts = conflicts
        self._file_list.clear()
        self._current_path = None

        for conflict in conflicts:
            item = QListWidgetItem(conflict["path"])
            item.setData(Qt.ItemDataRole.UserRole, conflict["path"])
            self._file_list.addItem(item)

        count = len(conflicts)
        self._header_label.setText(f"Merge Conflicts ({count} file(s))")
        self._commit_btn.setEnabled(count == 0)

        self._ours_editor.clear()
        self._result_editor.clear()
        self._theirs_editor.clear()
        self._resolve_btn.setEnabled(False)

    def mark_resolved(self, path: str):
        """Remove a resolved file from the list."""
        for i in range(self._file_list.count()):
            item = self._file_list.item(i)
            if item and item.data(Qt.ItemDataRole.UserRole) == path:
                self._file_list.takeItem(i)
                break

        self._conflicts = [c for c in self._conflicts if c["path"] != path]
        remaining = len(self._conflicts)
        self._header_label.setText(f"Merge Conflicts ({remaining} file(s))")
        self._commit_btn.setEnabled(remaining == 0)

        if self._current_path == path:
            self._current_path = None
            self._ours_editor.clear()
            self._result_editor.clear()
            self._theirs_editor.clear()
            self._resolve_btn.setEnabled(False)

    @Slot(QListWidgetItem, QListWidgetItem)
    def _on_file_selected(self, current, previous):
        if not current:
            return
        path = current.data(Qt.ItemDataRole.UserRole)
        self._current_path = path

        conflict = next((c for c in self._conflicts if c["path"] == path), None)
        if not conflict:
            return

        ours = conflict.get("ours")
        theirs = conflict.get("theirs")

        ours_text = ours.decode("utf-8", errors="replace") if ours else ""
        theirs_text = theirs.decode("utf-8", errors="replace") if theirs else ""

        self._ours_editor.setPlainText(ours_text)
        self._theirs_editor.setPlainText(theirs_text)

        # Default result to ours content
        self._result_editor.setPlainText(ours_text)
        self._strategy_combo.setCurrentIndex(0)
        self._resolve_btn.setEnabled(True)
        self._external_merge_btn.setEnabled(True)

    @Slot(int)
    def _on_strategy_changed(self, index: int):
        if index == 1:  # Accept Ours
            self._result_editor.setPlainText(self._ours_editor.toPlainText())
        elif index == 2:  # Accept Theirs
            self._result_editor.setPlainText(self._theirs_editor.toPlainText())

    @Slot()
    def _on_resolve(self):
        if not self._current_path:
            return
        content = self._result_editor.toPlainText().encode("utf-8")
        self.conflict_resolved.emit(self._current_path, content)

    @Slot()
    def _on_external_merge(self):
        """Emit signal to open the current conflict in an external merge tool."""
        if self._current_path:
            self.external_merge_requested.emit(self._current_path)

    def clear(self):
        """Clear the view."""
        self._conflicts = []
        self._current_path = None
        self._file_list.clear()
        self._ours_editor.clear()
        self._result_editor.clear()
        self._theirs_editor.clear()
        self._header_label.setText("Merge Conflicts")
        self._commit_btn.setEnabled(False)
        self._resolve_btn.setEnabled(False)
        self._external_merge_btn.setEnabled(False)
