"""Welcome screen shown when no repository is open."""

from __future__ import annotations

import os
import time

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

from gitmgr.constants import APP_BUILD, APP_NAME, APP_RELEASE, APP_VERSION
from gitmgr.utils.icons import app_icon, ui_icon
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
        layout.setContentsMargins(60, 40, 60, 40)

        logo = QLabel()
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon = app_icon()
        if not icon.isNull():
            pixmap = icon.pixmap(96, 96)
            if not pixmap.isNull():
                logo.setPixmap(pixmap)
        layout.addWidget(logo)

        # Title: the product name only; the version goes in a quiet line below.
        title = QLabel(APP_NAME)
        title_font = QFont()
        title_font.setPointSize(28)
        title_font.setBold(True)
        title.setFont(title_font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        # Subtitle
        subtitle = QLabel("A cross-platform Git repository manager")
        subtitle_font = QFont()
        subtitle_font.setPointSize(13)
        subtitle.setFont(subtitle_font)
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setStyleSheet("color: #6a737d;")
        layout.addWidget(subtitle)

        version_text = f"Version {APP_RELEASE}"
        if APP_BUILD:
            version_text += " \u00b7 development build"
        self._version_label = QLabel(version_text)
        self._version_label.setObjectName("welcomeVersionLabel")
        version_font = QFont()
        version_font.setPointSize(10)
        self._version_label.setFont(version_font)
        self._version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._version_label.setStyleSheet("color: #8b949e;")
        self._version_label.setToolTip(
            f"{APP_NAME} {APP_VERSION}" + (f"\n{APP_BUILD}" if APP_BUILD else "")
        )
        self._version_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        layout.addWidget(self._version_label)

        layout.addSpacing(24)

        # Quick action buttons row
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        open_btn = QPushButton(ui_icon("folder-open"), "  Open Repository...")
        open_btn.setFixedSize(200, 36)
        open_btn.clicked.connect(self.open_requested)
        btn_layout.addWidget(open_btn)

        clone_btn = QPushButton(ui_icon("clone"), "  Clone Repository...")
        clone_btn.setFixedSize(200, 36)
        clone_btn.clicked.connect(self.clone_requested)
        btn_layout.addWidget(clone_btn)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        layout.addSpacing(24)

        # Search/filter
        self._search_edit = QLineEdit()
        self._search_edit.setPlaceholderText("\u2315  Filter repositories...")
        self._search_edit.setClearButtonEnabled(True)
        self._search_edit.setFixedHeight(30)
        self._search_edit.textChanged.connect(self._filter_repos)
        layout.addWidget(self._search_edit)

        layout.addSpacing(12)

        # Bookmarked repositories section
        self._bookmarks_label = QLabel("\u2605  Bookmarks")
        self._bookmarks_label.setStyleSheet(
            "font-weight: bold; font-size: 13px; padding: 2px 0;"
        )
        layout.addWidget(self._bookmarks_label)

        self._bookmarks_list = QListWidget()
        self._bookmarks_list.setAlternatingRowColors(True)
        self._bookmarks_list.setMaximumHeight(120)
        self._bookmarks_list.itemClicked.connect(self._on_item_activated)
        self._bookmarks_list.itemDoubleClicked.connect(self._on_item_activated)
        layout.addWidget(self._bookmarks_list)

        layout.addSpacing(12)

        # Recent repositories section
        recent_label = QLabel("\u29D7  Recent Repositories")
        recent_label.setStyleSheet(
            "font-weight: bold; font-size: 13px; padding: 2px 0;"
        )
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
        """Reload recent repos from QSettings, grouped by recency."""
        self._recent_list.clear()
        settings = QSettings()
        recent = settings.value("recent_repos", []) or []

        valid = []
        now = time.time()
        day_seconds = 86400
        for path in recent:
            if os.path.isdir(path):
                try:
                    mtime = os.path.getmtime(path)
                except OSError:
                    mtime = 0
                age_days = (now - mtime) / day_seconds
                valid.append((path, age_days))

        if valid:
            # Group by recency
            groups = [
                ("Today", []),
                ("This Week", []),
                ("Older", []),
            ]
            for path, age in valid:
                if age < 1:
                    groups[0][1].append(path)
                elif age < 7:
                    groups[1][1].append(path)
                else:
                    groups[2][1].append(path)

            for label, paths in groups:
                if not paths:
                    continue
                # Section header item
                header = QListWidgetItem(f"  {label}")
                header.setFlags(Qt.ItemFlag.NoItemFlags)
                header_font = header.font()
                header_font.setBold(True)
                header_font.setPointSize(header_font.pointSize() - 1)
                header.setFont(header_font)
                self._recent_list.addItem(header)

                for path in paths:
                    name = os.path.basename(path)
                    item = QListWidgetItem(f"    {name}\n    {path}")
                    item.setData(Qt.ItemDataRole.UserRole, path)
                    self._recent_list.addItem(item)

        has_items = any(
            self._recent_list.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(self._recent_list.count())
        ) if self._recent_list.count() > 0 else False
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
