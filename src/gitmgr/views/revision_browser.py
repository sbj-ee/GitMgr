"""Revision browser for viewing file trees at any commit."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtGui import QFont, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QTextEdit,
    QPushButton,
    QSplitter,
    QStyle,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

try:
    from pygments import highlight as pygments_highlight
    from pygments.formatters import HtmlFormatter
    from pygments.lexers import get_lexer_for_filename, TextLexer
    from pygments.util import ClassNotFound
    HAS_PYGMENTS = True
except ImportError:
    HAS_PYGMENTS = False

from gitmgr.core.datatypes import TreeEntry
from gitmgr.core.repository import GitRepository
from gitmgr.utils.constants import mono_font


class LineNumberArea(QWidget):
    """Line number gutter for a QTextEdit."""

    def __init__(self, editor: QTextEdit, parent=None):
        super().__init__(parent or editor)
        self._editor = editor
        self._editor.document().blockCountChanged.connect(self._update_width)
        self._editor.verticalScrollBar().valueChanged.connect(self.update)
        self._editor.document().documentLayout().documentSizeChanged.connect(self.update)
        self._update_width()

    def _update_width(self):
        """Recalculate gutter width based on line count."""
        count = max(1, self._editor.document().blockCount())
        digits = len(str(count))
        width = self.fontMetrics().horizontalAdvance("9") * (digits + 2) + 8
        if self.width() != width:
            self.setFixedWidth(width)

    def paintEvent(self, event):
        """Paint line numbers aligned with text blocks."""
        from PySide6.QtGui import QPainter, QColor, QFontMetrics
        painter = QPainter(self)
        painter.fillRect(event.rect(), QColor("#f0f0f0"))
        painter.setPen(QColor("#999"))
        painter.setFont(self._editor.font())

        block = self._editor.document().begin()
        block_num = 0
        content_offset = self._editor.verticalScrollBar().value()

        while block.isValid():
            layout = block.layout()
            if layout:
                pos = layout.position()
                top = int(pos.y()) - content_offset
                height = int(layout.boundingRect().height())
                if top + height >= 0 and top <= self.height():
                    painter.drawText(
                        0, top, self.width() - 4, height,
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                        str(block_num + 1),
                    )
            block_num += 1
            block = block.next()

        painter.end()


class RevisionBrowserView(QWidget):
    """Browse the file tree at a specific commit.

    Provides a tree view on the left for navigating directories and files,
    and a read-only text viewer on the right for displaying file contents.
    Directories are lazy-loaded on expansion.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._repo: Optional[GitRepository] = None
        self._commit_oid: Optional[str] = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Header showing commit info
        self._header_label = QLabel("")
        self._header_label.setStyleSheet("font-weight: bold; padding: 4px;")
        layout.addWidget(self._header_label)

        # Horizontal splitter: tree on left, content on right
        self._splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left side: file/directory tree
        self._tree_view = QTreeView()
        self._tree_model = QStandardItemModel()
        self._tree_model.setHorizontalHeaderLabels(["Name", "Size"])
        self._tree_view.setModel(self._tree_model)
        self._tree_view.setEditTriggers(QTreeView.EditTrigger.NoEditTriggers)
        self._tree_view.setHeaderHidden(False)
        self._tree_view.clicked.connect(self._on_item_clicked)
        self._tree_view.expanded.connect(self._on_item_expanded)
        self._splitter.addWidget(self._tree_view)

        # Right side: file content viewer + save button
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)

        self._content_edit = QTextEdit()
        self._content_edit.setReadOnly(True)
        font = mono_font()
        self._content_edit.setFont(font)

        # Line numbers
        content_with_lines = QWidget()
        content_layout = QHBoxLayout(content_with_lines)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        self._line_number_area = LineNumberArea(self._content_edit)
        content_layout.addWidget(self._line_number_area)
        content_layout.addWidget(self._content_edit)
        right_layout.addWidget(content_with_lines)

        button_layout = QHBoxLayout()
        button_layout.addStretch()
        self._save_button = QPushButton("Save As...")
        self._save_button.setEnabled(False)
        self._save_button.clicked.connect(self._on_save_as)
        button_layout.addWidget(self._save_button)
        right_layout.addLayout(button_layout)

        self._splitter.addWidget(right_widget)
        self._splitter.setStretchFactor(0, 1)
        self._splitter.setStretchFactor(1, 2)

        layout.addWidget(self._splitter)

        # Track the currently viewed blob for Save As
        self._current_blob_oid: Optional[str] = None
        self._current_file_name: Optional[str] = None

    def set_commit(self, repo: GitRepository, oid: str):
        """Load the file tree at the given commit.

        Args:
            repo: The GitRepository instance to browse.
            oid: Hex OID of the commit to browse.
        """
        self._repo = repo
        self._commit_oid = oid
        self._current_blob_oid = None
        self._current_file_name = None
        self._save_button.setEnabled(False)
        self._content_edit.clear()

        # Update header with commit info
        try:
            info = repo.get_commit_info(oid)
            self._header_label.setText(
                f"Commit {info.short_oid} — {info.summary} "
                f"({info.author_name}, {info.author_date.strftime('%Y-%m-%d %H:%M')})"
            )
        except Exception:
            self._header_label.setText(f"Commit {oid[:7]}")

        # Populate root tree
        self._tree_model.clear()
        self._tree_model.setHorizontalHeaderLabels(["Name", "Size"])

        try:
            entries = repo.list_tree(oid)
        except Exception:
            return

        self._populate_items(self._tree_model.invisibleRootItem(), entries)

    def _populate_items(self, parent_item: QStandardItem, entries: list[TreeEntry]):
        """Add tree entries as children of the given parent item."""
        dir_icon = self.style().standardIcon(
            QStyle.StandardPixmap.SP_DirIcon
        )
        file_icon = self.style().standardIcon(
            QStyle.StandardPixmap.SP_FileIcon
        )

        for entry in entries:
            name_item = QStandardItem(entry.name)
            name_item.setData(entry, Qt.ItemDataRole.UserRole)

            if entry.is_tree:
                name_item.setIcon(dir_icon)
                size_item = QStandardItem("")
                # Add a placeholder child so the expand arrow appears
                placeholder = QStandardItem("")
                placeholder.setData("__placeholder__", Qt.ItemDataRole.UserRole)
                name_item.appendRow([placeholder, QStandardItem("")])
            else:
                name_item.setIcon(file_icon)
                size_item = QStandardItem(self._format_size(entry.size))

            size_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            parent_item.appendRow([name_item, size_item])

    def _set_highlighted_content(self, filename: str, content: str):
        """Set file content with syntax highlighting if available."""
        if HAS_PYGMENTS and content:
            try:
                lexer = get_lexer_for_filename(filename)
            except ClassNotFound:
                lexer = None

            if lexer:
                formatter = HtmlFormatter(
                    nowrap=False, noclasses=False, style="default",
                    prestyles="font-family: monospace; font-size: 12px;",
                )
                html = pygments_highlight(content, lexer, formatter)
                css = formatter.get_style_defs(".highlight")
                full_html = f"<style>{css}</style>{html}"
                self._content_edit.setHtml(full_html)
                return

        # Fallback: plain text
        self._content_edit.setPlainText(content)

    @Slot()
    def _on_item_clicked(self, index):
        """Handle click on a tree item — show file content if it is a blob."""
        # Map to first column to get the name item with our data
        name_index = index.siblingAtColumn(0)
        item = self._tree_model.itemFromIndex(name_index)
        if item is None:
            return

        entry = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(entry, TreeEntry):
            return

        if entry.is_tree:
            # Directory click — just toggle expansion, content handled by expanded signal
            return

        # Blob: load and display content
        if self._repo is None:
            return

        try:
            data = self._repo.get_blob_content(entry.oid)
        except Exception:
            self._content_edit.setPlainText(f"(Error reading {entry.path})")
            self._current_blob_oid = None
            self._current_file_name = None
            self._save_button.setEnabled(False)
            return

        self._current_blob_oid = entry.oid
        self._current_file_name = entry.name
        self._save_button.setEnabled(True)

        # Try to decode as text; fall back to hex display for binary
        try:
            text = data.decode("utf-8")
            self._set_highlighted_content(entry.name, text)
        except UnicodeDecodeError:
            self._content_edit.setPlainText(
                f"(Binary file: {entry.name}, {self._format_size(entry.size)})"
            )

    @Slot()
    def _on_item_expanded(self, index):
        """Lazy-load children when a directory is expanded."""
        item = self._tree_model.itemFromIndex(index)
        if item is None:
            return

        entry = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(entry, TreeEntry) or not entry.is_tree:
            return

        # Check if children are already loaded (placeholder present)
        if item.rowCount() == 1:
            child = item.child(0, 0)
            if child is not None and child.data(Qt.ItemDataRole.UserRole) == "__placeholder__":
                # Remove placeholder and load real children
                item.removeRows(0, 1)
            else:
                # Already loaded
                return
        elif item.rowCount() > 0:
            # Check if first child is a real entry (already loaded)
            child = item.child(0, 0)
            if child is not None and isinstance(
                child.data(Qt.ItemDataRole.UserRole), TreeEntry
            ):
                return

        if self._repo is None or self._commit_oid is None:
            return

        try:
            children = self._repo.list_tree(self._commit_oid, path=entry.path)
        except Exception:
            return

        self._populate_items(item, children)

    @Slot()
    def _on_save_as(self):
        """Save the currently viewed blob to a file."""
        if self._repo is None or self._current_blob_oid is None:
            return

        suggested_name = self._current_file_name or "file"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save File As",
            suggested_name,
            "All Files (*)",
        )
        if not path:
            return

        try:
            data = self._repo.get_blob_content(self._current_blob_oid)
            with open(path, "wb") as f:
                f.write(data)
        except Exception:
            pass  # Silently fail; could add error dialog later

    def clear(self):
        """Clear the revision browser."""
        self._repo = None
        self._commit_oid = None
        self._current_blob_oid = None
        self._current_file_name = None
        self._tree_model.clear()
        self._tree_model.setHorizontalHeaderLabels(["Name", "Size"])
        self._content_edit.clear()
        self._header_label.setText("")
        self._save_button.setEnabled(False)

    @staticmethod
    def _format_size(size: int) -> str:
        """Format a file size in human-readable form."""
        if size < 1024:
            return f"{size} B"
        elif size < 1024 * 1024:
            return f"{size / 1024:.1f} KB"
        elif size < 1024 * 1024 * 1024:
            return f"{size / (1024 * 1024):.1f} MB"
        else:
            return f"{size / (1024 * 1024 * 1024):.1f} GB"
