"""Repository statistics dialog."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from gitmgr.core.stats_ops import RepositoryStats


class RepoStatsDialog(QDialog):
    """Dialog displaying aggregate repository statistics and contributors."""

    def __init__(self, stats: RepositoryStats, parent=None):
        super().__init__(parent)
        self._stats = stats
        self.setWindowTitle("Repository Statistics")
        self.setMinimumWidth(500)
        self.setMinimumHeight(400)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # General stats group
        general = QGroupBox("General")
        gl = QVBoxLayout(general)
        gl.addWidget(QLabel(f"<b>Total Commits:</b> {self._stats.total_commits:,}"))
        gl.addWidget(QLabel(f"<b>Tracked Files:</b> {self._stats.tracked_files:,}"))
        gl.addWidget(QLabel(f"<b>Branches:</b> {self._stats.total_branches}"))
        gl.addWidget(QLabel(f"<b>Tags:</b> {self._stats.total_tags}"))
        gl.addWidget(
            QLabel(f"<b>Repository Size:</b> {self._stats.repository_size_mb:.2f} MB")
        )
        if self._stats.first_commit_date:
            gl.addWidget(
                QLabel(f"<b>First Commit:</b> {self._stats.first_commit_date}")
            )
        if self._stats.last_commit_date:
            gl.addWidget(
                QLabel(f"<b>Last Commit:</b> {self._stats.last_commit_date}")
            )
        layout.addWidget(general)

        # Contributors table
        contrib = QGroupBox(f"Contributors ({len(self._stats.contributors)})")
        cl = QVBoxLayout(contrib)
        table = QTableWidget()
        table.setColumnCount(3)
        table.setHorizontalHeaderLabels(["Name", "Email", "Commits"])
        table.setRowCount(len(self._stats.contributors))
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        for row, c in enumerate(self._stats.contributors):
            table.setItem(row, 0, QTableWidgetItem(c.name))
            table.setItem(row, 1, QTableWidgetItem(c.email))
            count_item = QTableWidgetItem(str(c.commit_count))
            count_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            table.setItem(row, 2, count_item)
        table.resizeColumnsToContents()
        cl.addWidget(table)
        layout.addWidget(contrib)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
