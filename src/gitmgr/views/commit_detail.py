"""Commit detail panel shown when a commit is selected in history."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, Qt, Slot
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QLabel,
    QListView,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.datatypes import CommitInfo, DiffFileInfo, FileEntry, FileStatus
from gitmgr.models.file_status_model import FileStatusModel
from gitmgr.views.diff_viewer import DiffViewer


class CommitDetailView(QWidget):
    """Shows detailed info for a selected commit with file list and diff."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._file_diffs: dict[str, DiffFileInfo] = {}
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Orientation.Vertical)

        # Top: commit metadata
        meta_widget = QWidget()
        meta_layout = QVBoxLayout(meta_widget)
        meta_layout.setContentsMargins(8, 8, 8, 4)

        self._sha_label = QLabel("")
        self._sha_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        mono = QFont("Menlo", 11)
        mono.setStyleHint(QFont.StyleHint.Monospace)
        mono.setFamilies(["Menlo", "Consolas", "DejaVu Sans Mono"])
        self._sha_label.setFont(mono)
        self._sha_label.setStyleSheet("color: #666;")
        meta_layout.addWidget(self._sha_label)

        self._author_label = QLabel("")
        meta_layout.addWidget(self._author_label)

        self._date_label = QLabel("")
        self._date_label.setStyleSheet("color: #666;")
        meta_layout.addWidget(self._date_label)

        self._message_label = QLabel("")
        self._message_label.setWordWrap(True)
        self._message_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        meta_layout.addWidget(self._message_label)

        splitter.addWidget(meta_widget)

        # Middle: file list
        self._file_model = FileStatusModel()
        self._file_list = QListView()
        self._file_list.setModel(self._file_model)
        self._file_list.clicked.connect(self._on_file_clicked)
        splitter.addWidget(self._file_list)

        # Bottom: embedded diff viewer (read-only, no stage/unstage)
        self._diff_viewer = DiffViewer()
        self._diff_viewer.set_read_only(True)
        splitter.addWidget(self._diff_viewer)

        splitter.setSizes([80, 120, 300])
        layout.addWidget(splitter)

    def display_commit(
        self,
        commit: CommitInfo,
        file_diffs: list[DiffFileInfo] | None = None,
    ):
        """Show details for a commit, optionally with file diffs."""
        self._sha_label.setText(commit.oid)
        self._author_label.setText(
            f"{commit.author_name} <{commit.author_email}>"
        )
        self._date_label.setText(
            commit.author_date.strftime("%Y-%m-%d %H:%M:%S %z")
        )
        self._message_label.setText(commit.message)

        self._file_diffs.clear()
        self._diff_viewer.clear()

        if file_diffs:
            entries = []
            for fd in file_diffs:
                path = fd.new_path or fd.old_path or ""
                self._file_diffs[path] = fd
                entries.append(FileEntry(
                    path=path,
                    status=fd.status,
                    is_binary=fd.is_binary,
                ))
            self._file_model.refresh(entries)
        else:
            self._file_model.refresh([])

    @Slot(QModelIndex)
    def _on_file_clicked(self, index: QModelIndex):
        """Show the diff for the clicked file."""
        entry = self._file_model.entry_at(index.row())
        if not entry:
            return
        diff = self._file_diffs.get(entry.path)
        if diff:
            self._diff_viewer.display_diff(diff, is_staged=False)

    def clear(self):
        """Clear the detail view."""
        self._sha_label.setText("")
        self._author_label.setText("")
        self._date_label.setText("")
        self._message_label.setText("")
        self._file_model.refresh([])
        self._file_diffs.clear()
        self._diff_viewer.clear()
