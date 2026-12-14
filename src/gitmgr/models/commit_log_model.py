"""Qt model for commit history with lazy loading."""

from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt

from gitmgr.core.datatypes import CommitInfo
from gitmgr.utils.dates import format_full, format_relative

# Column definitions
COLUMNS = ["Description", "Author", "Date", "SHA"]
COL_GRAPH = 0
COL_AUTHOR = 1
COL_DATE = 2
COL_SHA = 3


class CommitLogRole:
    """Custom roles for commit log data."""
    CommitInfoRole = Qt.ItemDataRole.UserRole + 1
    CommitOidRole = Qt.ItemDataRole.UserRole + 2


class CommitLogModel(QAbstractTableModel):
    """Table model for commit history.

    Supports lazy loading via canFetchMore/fetchMore.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._commits: list[CommitInfo] = []
        self._has_more = False
        self._fetch_callback = None

    def set_fetch_callback(self, callback):
        """Set the callback for fetching more commits.

        callback(skip: int, count: int) -> list[CommitInfo]
        """
        self._fetch_callback = callback

    def set_commits(self, commits: list[CommitInfo], has_more: bool = False):
        """Replace all commits with a new batch."""
        self.beginResetModel()
        self._commits = list(commits)
        self._has_more = has_more
        self.endResetModel()

    def append_commits(self, commits: list[CommitInfo], has_more: bool = False):
        """Append more commits (for lazy loading)."""
        if not commits:
            self._has_more = has_more
            return
        start = len(self._commits)
        self.beginInsertRows(QModelIndex(), start, start + len(commits) - 1)
        self._commits.extend(commits)
        self._has_more = has_more
        self.endInsertRows()

    def set_has_more(self, has_more: bool):
        """Update whether more commits can be loaded."""
        self._has_more = has_more

    def rowCount(self, parent=QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._commits)

    def columnCount(self, parent=QModelIndex()) -> int:
        return len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return COLUMNS[section]
        return None

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self._commits):
            return None

        commit = self._commits[index.row()]
        col = index.column()

        if role == Qt.ItemDataRole.DisplayRole:
            if col == COL_GRAPH:
                return commit.summary  # Delegate draws graph + this text
            if col == COL_AUTHOR:
                return commit.author_name
            if col == COL_DATE:
                return format_relative(commit.author_date)
            if col == COL_SHA:
                return commit.short_oid

        if role == Qt.ItemDataRole.ToolTipRole:
            if col == COL_GRAPH:
                return commit.message
            if col == COL_SHA:
                return commit.oid
            if col == COL_DATE:
                return format_full(commit.author_date)
            if col == COL_AUTHOR:
                return f"{commit.author_name} <{commit.author_email}>"

        if role == CommitLogRole.CommitInfoRole:
            return commit

        if role == CommitLogRole.CommitOidRole:
            return commit.oid

        return None

    def canFetchMore(self, parent=QModelIndex()) -> bool:
        return self._has_more

    def fetchMore(self, parent=QModelIndex()):
        if not self._has_more or not self._fetch_callback:
            return

        skip = len(self._commits)
        from gitmgr.constants import COMMIT_BATCH_SIZE

        new_commits = self._fetch_callback(skip, COMMIT_BATCH_SIZE)
        has_more = len(new_commits) >= COMMIT_BATCH_SIZE
        self.append_commits(new_commits, has_more)

    def commit_at(self, row: int) -> CommitInfo | None:
        if 0 <= row < len(self._commits):
            return self._commits[row]
        return None

    def commits(self) -> list[CommitInfo]:
        return list(self._commits)
