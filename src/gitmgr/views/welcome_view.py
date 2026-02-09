"""Welcome screen shown when no repository is open."""

from __future__ import annotations

import os

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from gitmgr.constants import APP_DISPLAY_NAME
from gitmgr.utils.settings import SettingsManager


class WelcomeView(QWidget):
    """Welcome screen with recent repositories list, bookmarks, and clone.

    Signals:
        repo_selected(str): Emitted when a recent repo is clicked (path).
        open_requested(): Emitted when "Open Repository" button is clicked.
        clone_requested(): Emitted when "Clone Repository" button is clicked.
    """

    repo_selected = Signal(str)
    open_requested = Signal()
    clone_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()
        self.refresh_recents()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 40, 40, 40)

        # Title
        title = QLabel(APP_DISPLAY_NAME)
        title_font = QFont()
        title_font.setPointSize(24)
        title_font.setBold(True)
        title.setFont(title_font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        # Subtitle
        subtitle = QLabel("A cross-platform Git repository manager")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setStyleSheet("color: #6a737d; font-size: 14px;")
        layout.addWidget(subtitle)

        layout.addSpacing(20)

        # Action buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        open_btn = QPushButton("Open Repository...")
        open_btn.setFixedWidth(200)
        open_btn.clicked.connect(self.open_requested)
        btn_layout.addWidget(open_btn)

        clone_btn = QPushButton("Clone Repository...")
        clone_btn.setFixedWidth(200)
        clone_btn.clicked.connect(self.clone_requested)
        btn_layout.addWidget(clone_btn)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        layout.addSpacing(20)

        # Search/filter
        self._search_edit = QLineEdit()
        self._search_edit.setPlaceholderText("Filter repositories...")
        self._search_edit.setClearButtonEnabled(True)
        self._search_edit.textChanged.connect(self._filter_repos)
        layout.addWidget(self._search_edit)

        layout.addSpacing(8)

        # Bookmarked repositories section
        bookmarks_label = QLabel("Bookmarks")
        bookmarks_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout.addWidget(bookmarks_label)

        self._bookmarks_list = QListWidget()
        self._bookmarks_list.setAlternatingRowColors(True)
        self._bookmarks_list.setMaximumHeight(120)
        self._bookmarks_list.itemClicked.connect(self._on_item_activated)
        self._bookmarks_list.itemDoubleClicked.connect(self._on_item_activated)
        layout.addWidget(self._bookmarks_list)

        layout.addSpacing(8)

        # Recent repositories section
        recent_label = QLabel("Recent Repositories")
        recent_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout.addWidget(recent_label)

        self._recent_list = QListWidget()
        self._recent_list.setAlternatingRowColors(True)
        self._recent_list.itemDoubleClicked.connect(self._on_item_activated)
        self._recent_list.itemClicked.connect(self._on_item_activated)
        layout.addWidget(self._recent_list)

        # Clear recents button
        footer = QHBoxLayout()
        footer.addStretch()
        self._clear_btn = QPushButton("Clear Recent")
        self._clear_btn.clicked.connect(self._clear_recents)
        footer.addWidget(self._clear_btn)
        layout.addLayout(footer)

    def refresh_recents(self):
        """Reload recent repos and bookmarks from settings."""
        self._refresh_bookmarks()
        self._refresh_recent_list()

    def _refresh_bookmarks(self):
        """Reload bookmarked repos."""
        self._bookmarks_list.clear()
        settings = SettingsManager()
        bookmarks = settings.bookmarked_repos

        for path in bookmarks:
            if os.path.isdir(path):
                name = os.path.basename(path)
                item = QListWidgetItem(f"\u2605 {name}\n{path}")
                item.setData(Qt.ItemDataRole.UserRole, path)
                self._bookmarks_list.addItem(item)

        self._bookmarks_list.setVisible(self._bookmarks_list.count() > 0)

    def _refresh_recent_list(self):
        """Reload recent repos from QSettings."""
        self._recent_list.clear()
        settings = QSettings()
        recent = settings.value("recent_repos", []) or []

        valid = []
        for path in recent:
            if os.path.isdir(path):
                valid.append(path)

        for path in valid:
            name = os.path.basename(path)
            item = QListWidgetItem(f"{name}\n{path}")
            item.setData(Qt.ItemDataRole.UserRole, path)
            self._recent_list.addItem(item)

        has_items = self._recent_list.count() > 0
        self._clear_btn.setEnabled(has_items)
        if not has_items:
            placeholder = QListWidgetItem("No recent repositories")
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            self._recent_list.addItem(placeholder)

    def _filter_repos(self, text: str):
        """Filter both bookmark and recent lists by search text."""
        text_lower = text.lower()
        for list_widget in (self._bookmarks_list, self._recent_list):
            for i in range(list_widget.count()):
                item = list_widget.item(i)
                if item.data(Qt.ItemDataRole.UserRole):
                    item.setHidden(text_lower not in item.text().lower())

    def _on_item_activated(self, item: QListWidgetItem):
        path = item.data(Qt.ItemDataRole.UserRole)
        if path:
            self.repo_selected.emit(path)

    def _clear_recents(self):
        settings = QSettings()
        settings.setValue("recent_repos", [])
        self.refresh_recents()
