"""Dialog showing the user's Git configuration."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from gitmgr.core.datatypes import GitConfigEntry, GitConfigInfo


class GitConfigDialog(QDialog):
    """Read-only dialog displaying effective Git configuration."""

    def __init__(self, info: GitConfigInfo, parent=None):
        super().__init__(parent)
        self._info = info
        self.setWindowTitle("Git Configuration")
        self.setMinimumWidth(640)
        self.setMinimumHeight(420)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        intro = QLabel(
            "Effective Git settings for commits and remotes. "
            "When a repository is open, local config overrides global values."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        paths = QGroupBox("Environment")
        paths_layout = QVBoxLayout(paths)
        paths_layout.addWidget(QLabel(f"<b>Git version:</b> {self._info.git_version}"))
        paths_layout.addWidget(
            QLabel(f"<b>Global config:</b> {self._info.global_config_path}")
        )
        if self._info.repo_path:
            local_path = self._info.local_config_path or "(none)"
            paths_layout.addWidget(
                QLabel(f"<b>Repository:</b> {self._info.repo_path}")
            )
            paths_layout.addWidget(
                QLabel(f"<b>Local config:</b> {local_path}")
            )
        layout.addWidget(paths)

        self._table = QTableWidget()
        self._table.setColumnCount(3)
        self._table.setHorizontalHeaderLabels(["Setting", "Value", "Source"])
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._table.verticalHeader().hide()
        self._table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self._table)

        self._show_all = QCheckBox("Show all settings")
        self._show_all.toggled.connect(self._refresh_table)
        layout.addWidget(self._show_all)

        self._refresh_table(False)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _refresh_table(self, show_all: bool):
        entries = self._info.all_entries if show_all else self._info.summary_entries
        self._populate_table(entries)

    def _populate_table(self, entries: tuple[GitConfigEntry, ...] | list[GitConfigEntry]):
        self._table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            key_item = QTableWidgetItem(entry.key)
            value_item = QTableWidgetItem(entry.value)
            origin_item = QTableWidgetItem(entry.origin or "—")
            value_item.setToolTip(entry.value)
            origin_item.setToolTip(entry.origin)
            self._table.setItem(row, 0, key_item)
            self._table.setItem(row, 1, value_item)
            self._table.setItem(row, 2, origin_item)
        self._table.resizeColumnsToContents()
        if self._table.columnWidth(1) > 320:
            self._table.setColumnWidth(1, 320)
