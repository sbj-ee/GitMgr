"""Qt model for file status entries (working copy view)."""

from __future__ import annotations

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

from gitmgr.core.datatypes import FileEntry, FileStatus

# Status display strings
_STATUS_LABELS = {
    FileStatus.MODIFIED: "Modified",
    FileStatus.ADDED: "Added",
    FileStatus.DELETED: "Deleted",
    FileStatus.RENAMED: "Renamed",
    FileStatus.COPIED: "Copied",
    FileStatus.UNTRACKED: "Untracked",
    FileStatus.CONFLICTED: "Conflicted",
    FileStatus.TYPECHANGE: "Type Change",
    FileStatus.IGNORED: "Ignored",
    FileStatus.UNMODIFIED: "",
}

# Status single-char indicators
_STATUS_CHARS = {
    FileStatus.MODIFIED: "M",
    FileStatus.ADDED: "A",
    FileStatus.DELETED: "D",
    FileStatus.RENAMED: "R",
    FileStatus.COPIED: "C",
    FileStatus.UNTRACKED: "?",
    FileStatus.CONFLICTED: "!",
    FileStatus.TYPECHANGE: "T",
}

# Status colors for icon circles
_STATUS_COLORS: dict[FileStatus, QColor] = {
    FileStatus.MODIFIED: QColor("#e8a230"),
    FileStatus.ADDED: QColor("#28a745"),
    FileStatus.DELETED: QColor("#d73a49"),
    FileStatus.RENAMED: QColor("#0366d6"),
    FileStatus.COPIED: QColor("#0366d6"),
    FileStatus.UNTRACKED: QColor("#6a737d"),
    FileStatus.CONFLICTED: QColor("#d73a49"),
    FileStatus.TYPECHANGE: QColor("#6e5494"),
}

_icon_cache: dict[FileStatus, QIcon] = {}


def _make_status_icon(color: QColor) -> QIcon:
    """Create a small filled-circle icon with the given color."""
    size = 12
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawEllipse(1, 1, size - 2, size - 2)
    painter.end()
    return QIcon(pixmap)


def _get_status_icon(status: FileStatus) -> QIcon | None:
    """Get a cached status icon for the given file status."""
    color = _STATUS_COLORS.get(status)
    if color is None:
        return None
    if status not in _icon_cache:
        _icon_cache[status] = _make_status_icon(color)
    return _icon_cache[status]


class FileStatusRole:
    """Custom data roles for file status model."""
    FileEntryRole = Qt.ItemDataRole.UserRole + 1
    FilePathRole = Qt.ItemDataRole.UserRole + 2
    FileStatusRole = Qt.ItemDataRole.UserRole + 3
    IsStagedRole = Qt.ItemDataRole.UserRole + 4


class FileStatusModel(QAbstractListModel):
    """Model for a list of FileEntry objects.

    Used for both the staged and unstaged file lists in the working copy view.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._entries: list[FileEntry] = []

    def refresh(self, entries: list[FileEntry]) -> None:
        """Replace all entries with a new list."""
        self.beginResetModel()
        self._entries = list(entries)
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._entries)

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self._entries):
            return None

        entry = self._entries[index.row()]

        if role == Qt.ItemDataRole.DisplayRole:
            return entry.path

        if role == Qt.ItemDataRole.DecorationRole:
            return _get_status_icon(entry.status)

        if role == Qt.ItemDataRole.ToolTipRole:
            label = _STATUS_LABELS.get(entry.status, "")
            return f"{entry.path} ({label})"

        if role == FileStatusRole.FileEntryRole:
            return entry

        if role == FileStatusRole.FilePathRole:
            return entry.path

        if role == FileStatusRole.FileStatusRole:
            return entry.status

        if role == FileStatusRole.IsStagedRole:
            return entry.is_staged

        return None

    def entry_at(self, index: int) -> FileEntry | None:
        """Get the FileEntry at a given row index."""
        if 0 <= index < len(self._entries):
            return self._entries[index]
        return None

    def entries(self) -> list[FileEntry]:
        """Get all current entries."""
        return list(self._entries)
