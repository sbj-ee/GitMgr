"""Commit detail panel shown when a commit is selected in history."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QRect, Qt, Signal, Slot
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QFrame,
    QListView,
    QScrollArea,
    QSplitter,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.datatypes import CommitInfo, DiffFileInfo, FileEntry, FileStatus
from gitmgr.models.file_status_model import FileStatusModel
from gitmgr.views.diff_viewer import DiffViewer
from gitmgr.utils.constants import apply_compact_layout, mono_font


class FileStatsDelegate(QStyledItemDelegate):
    """Delegate that draws per-file +/- stats right-aligned."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stats: dict[str, tuple[int, int]] = {}

    def set_stats(self, stats: dict[str, tuple[int, int]]):
        self._stats = stats

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex):
        # Draw the default content (icon + filename)
        super().paint(painter, option, index)

        path = index.data(Qt.ItemDataRole.DisplayRole)
        if not path or path not in self._stats:
            return

        adds, dels = self._stats[path]
        if adds == 0 and dels == 0:
            return

        parts = []
        if adds:
            parts.append(f"+{adds}")
        if dels:
            parts.append(f"-{dels}")
        text = "  ".join(parts)

        painter.save()
        font = painter.font()
        font.setPointSize(font.pointSize() - 1)
        painter.setFont(font)
        fm = painter.fontMetrics()
        text_width = fm.horizontalAdvance(text)

        rect = option.rect
        x = rect.right() - text_width - 8
        y = rect.top()
        stats_rect = QRect(x, y, text_width, rect.height())

        # Draw colored parts
        x_pos = x
        if adds:
            add_text = f"+{adds}"
            painter.setPen(QColor("#28a745"))
            painter.drawText(
                QRect(x_pos, y, fm.horizontalAdvance(add_text), rect.height()),
                Qt.AlignmentFlag.AlignVCenter,
                add_text,
            )
            x_pos += fm.horizontalAdvance(add_text + "  ")
        if dels:
            del_text = f"-{dels}"
            painter.setPen(QColor("#d73a49"))
            painter.drawText(
                QRect(x_pos, y, fm.horizontalAdvance(del_text), rect.height()),
                Qt.AlignmentFlag.AlignVCenter,
                del_text,
            )
        painter.restore()


class CommitDetailView(QWidget):
    """Shows detailed info for a selected commit with file list and diff."""

    parent_clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._file_diffs: dict[str, DiffFileInfo] = {}
        self._current_oid = ""
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setHandleWidth(3)

        # Top: commit metadata
        meta_widget = QWidget()
        meta_layout = QVBoxLayout(meta_widget)
        apply_compact_layout(meta_layout)

        # SHA row with copy button
        sha_row = QHBoxLayout()
        self._sha_label = QLabel("")
        self._sha_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        mono = mono_font()
        self._sha_label.setFont(mono)
        self._sha_label.setStyleSheet("color: #666;")
        sha_row.addWidget(self._sha_label)

        self._copy_btn = QToolButton()
        self._copy_btn.setText("Copy")
        self._copy_btn.setToolTip("Copy SHA to clipboard")
        self._copy_btn.setFixedHeight(22)
        self._copy_btn.clicked.connect(self._copy_sha)
        sha_row.addWidget(self._copy_btn)
        sha_row.addStretch()
        meta_layout.addLayout(sha_row)

        # Parent links
        self._parents_label = QLabel("")
        self._parents_label.setTextFormat(Qt.TextFormat.RichText)
        self._parents_label.setOpenExternalLinks(False)
        self._parents_label.linkActivated.connect(self._on_parent_link)
        self._parents_label.setStyleSheet("color: #666; font-size: 11px;")
        meta_layout.addWidget(self._parents_label)

        self._author_label = QLabel("")
        meta_layout.addWidget(self._author_label)

        self._committer_label = QLabel("")
        self._committer_label.setStyleSheet("color: #666; font-size: 11px;")
        self._committer_label.hide()
        meta_layout.addWidget(self._committer_label)

        self._date_label = QLabel("")
        self._date_label.setStyleSheet("color: #666;")
        meta_layout.addWidget(self._date_label)

        self._message_label = QLabel("")
        self._message_label.setWordWrap(True)
        self._message_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        meta_layout.addWidget(self._message_label)

        # Stats summary
        self._stats_label = QLabel("")
        self._stats_label.setStyleSheet("color: #666; font-size: 11px;")
        meta_layout.addWidget(self._stats_label)

        # The commit info scrolls, so a long message can't push the diff
        # into a sliver (the splitter can't shrink a pane below its content).
        self._meta_widget = meta_widget
        self._meta_scroll = QScrollArea()
        self._meta_scroll.setWidget(meta_widget)
        self._meta_scroll.setWidgetResizable(True)
        self._meta_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._meta_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self._meta_scroll.setMinimumHeight(40)
        splitter.addWidget(self._meta_scroll)

        # Middle: file list with stats delegate
        self._file_model = FileStatusModel()
        self._file_stats_delegate = FileStatsDelegate()
        self._file_list = QListView()
        self._file_list.setModel(self._file_model)
        self._file_list.setItemDelegate(self._file_stats_delegate)
        self._file_list.clicked.connect(self._on_file_clicked)
        # Arrow keys in the file list show that file's diff as well.
        self._file_list.selectionModel().currentChanged.connect(
            lambda current, _prev: self._on_file_clicked(current)
        )
        splitter.addWidget(self._file_list)

        # Bottom: embedded diff viewer (read-only, no stage/unstage)
        self._diff_viewer = DiffViewer()
        self._diff_viewer.set_read_only(True)
        splitter.addWidget(self._diff_viewer)

        splitter.setSizes([72, 96, 400])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 4)
        for i in range(3):
            splitter.setCollapsible(i, False)
        layout.addWidget(splitter)
        self._splitter = splitter
        # Once the user drags a divider, keep their sizes for every commit.
        self._user_sized = False
        splitter.splitterMoved.connect(self._on_splitter_moved)

    # Most of the panel height the commit info takes by default; the rest
    # of a long message scrolls.
    META_MAX_FRACTION = 0.3

    @property
    def diff_viewer(self) -> DiffViewer:
        """The panel's read-only diff viewer."""
        return self._diff_viewer

    def _on_splitter_moved(self, _pos: int, _index: int):
        self._user_sized = True

    def _fit_meta_height(self):
        """Size the commit-info pane to its content, up to a cap."""
        if self._user_sized:
            return
        sizes = self._splitter.sizes()
        total = sum(sizes)
        if total <= 0:
            return
        width = self._meta_scroll.viewport().width() or self._meta_scroll.width()
        layout = self._meta_widget.layout()
        if layout is not None and layout.hasHeightForWidth() and width > 0:
            wanted = layout.totalHeightForWidth(width)
        else:
            wanted = self._meta_widget.sizeHint().height()
        meta = max(40, min(wanted + 2, int(total * self.META_MAX_FRACTION)))
        files = sizes[1]
        diff = max(total - meta - files, 0)
        self._splitter.setSizes([meta, files, diff])

    def display_commit(
        self,
        commit: CommitInfo,
        file_diffs: list[DiffFileInfo] | None = None,
        loading: bool = False,
    ):
        """Show details for a commit.

        With ``loading=True`` the header and message appear immediately and
        the file list shows a loading state until set_file_diffs() is called.
        """
        self._current_oid = commit.oid
        self._sha_label.setText(commit.oid)

        # Parent links
        if commit.parent_oids:
            links = []
            for poid in commit.parent_oids:
                short = poid[:8]
                links.append(f"<a href='{poid}'>{short}</a>")
            self._parents_label.setText("Parents: " + ", ".join(links))
            self._parents_label.setVisible(True)
        else:
            self._parents_label.setVisible(False)

        self._author_label.setText(
            f"{commit.author_name} <{commit.author_email}>"
        )

        # Show committer if different from author
        if (
            commit.committer_name != commit.author_name
            or commit.committer_email != commit.author_email
        ):
            self._committer_label.setText(
                f"Committer: {commit.committer_name} <{commit.committer_email}>"
            )
            self._committer_label.setVisible(True)
        else:
            self._committer_label.setVisible(False)

        self._date_label.setText(
            commit.author_date.strftime("%Y-%m-%d %H:%M:%S %z")
        )
        self._message_label.setText(commit.message)
        self._meta_scroll.verticalScrollBar().setValue(0)
        self._fit_meta_height()

        if loading:
            self.show_loading()
        else:
            self.set_file_diffs(file_diffs)

    def show_loading(self):
        """Show that the commit's changed files are still being computed."""
        self._file_diffs.clear()
        self._file_stats_delegate.set_stats({})
        self._file_model.refresh([])
        self._diff_viewer.clear()
        self._diff_viewer.set_placeholder("Loading changes\u2026")
        self._stats_label.setText("Loading changes\u2026")
        self._stats_label.setVisible(True)

    def show_load_error(self):
        """Replace the loading state with a short failure notice."""
        self.set_file_diffs(None)
        self._stats_label.setText("Could not load this commit's changes")
        self._stats_label.setVisible(True)
        self._diff_viewer.set_placeholder("Changes unavailable")

    def set_file_diffs(self, file_diffs: list[DiffFileInfo] | None):
        """Fill the changed-files list and show the first file's diff."""
        self._file_diffs.clear()
        self._diff_viewer.clear()
        self._diff_viewer.set_placeholder("Select a file to see its changes")

        if file_diffs:
            entries = []
            stats: dict[str, tuple[int, int]] = {}
            total_adds = 0
            total_dels = 0
            for fd in file_diffs:
                path = fd.new_path or fd.old_path or ""
                self._file_diffs[path] = fd
                entries.append(FileEntry(
                    path=path,
                    status=fd.status,
                    is_binary=fd.is_binary,
                ))
                stats[path] = (fd.additions, fd.deletions)
                total_adds += fd.additions
                total_dels += fd.deletions

            self._file_stats_delegate.set_stats(stats)
            self._file_model.refresh(entries)

            # Stats summary
            n = len(file_diffs)
            parts = [f"{n} file{'s' if n != 1 else ''} changed"]
            if total_adds:
                parts.append(f"+{total_adds}")
            if total_dels:
                parts.append(f"-{total_dels}")
            self._stats_label.setText("  ".join(parts))
            self._stats_label.setVisible(True)

            # Show the first file's diff right away instead of an empty pane.
            first = self._file_model.index(0, 0)
            if first.isValid():
                sel = self._file_list.selectionModel()
                sel.blockSignals(True)  # render once, below
                self._file_list.setCurrentIndex(first)
                sel.blockSignals(False)
                self._file_list.viewport().update()
                self._on_file_clicked(first)
        else:
            self._file_stats_delegate.set_stats({})
            self._file_model.refresh([])
            self._stats_label.setText("")
            self._stats_label.setVisible(False)

    @property
    def current_oid(self) -> str:
        """OID of the commit being shown, or "" when empty."""
        return self._current_oid

    def _copy_sha(self):
        if self._current_oid:
            QApplication.clipboard().setText(self._current_oid)

    def _on_parent_link(self, oid: str):
        self.parent_clicked.emit(oid)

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
        self._current_oid = ""
        self._sha_label.setText("")
        self._parents_label.setText("")
        self._parents_label.setVisible(False)
        self._author_label.setText("")
        self._committer_label.setText("")
        self._committer_label.setVisible(False)
        self._date_label.setText("")
        self._message_label.setText("")
        self._stats_label.setText("")
        self._stats_label.setVisible(False)
        self._file_stats_delegate.set_stats({})
        self._file_model.refresh([])
        self._file_diffs.clear()
        self._diff_viewer.clear()
        self._diff_viewer.set_placeholder("Select a file to see its changes")
