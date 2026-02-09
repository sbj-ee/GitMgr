"""Dialog for adding Co-authored-by trailers to commit messages."""

from __future__ import annotations

import json

from PySide6.QtCore import QSettings, Qt, Signal, Slot
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

MAX_RECENT_COAUTHORS = 10


class CoauthorDialog(QDialog):
    """Dialog for adding Co-authored-by trailers to commit messages."""

    coauthor_selected = Signal(str, str)  # name, email

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add Co-author")
        self.setMinimumWidth(380)
        self._setup_ui()
        self._load_recent()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # Name field
        name_layout = QHBoxLayout()
        name_label = QLabel("Name:")
        name_label.setFixedWidth(50)
        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText("Co-author name")
        name_layout.addWidget(name_label)
        name_layout.addWidget(self._name_edit)
        layout.addLayout(name_layout)

        # Email field
        email_layout = QHBoxLayout()
        email_label = QLabel("Email:")
        email_label.setFixedWidth(50)
        self._email_edit = QLineEdit()
        self._email_edit.setPlaceholderText("Co-author email")
        email_layout.addWidget(email_label)
        email_layout.addWidget(self._email_edit)
        layout.addLayout(email_layout)

        # Add button
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        self._add_btn = QPushButton("Add")
        self._add_btn.setDefault(True)
        self._add_btn.clicked.connect(self._on_add)
        btn_layout.addWidget(self._add_btn)
        layout.addLayout(btn_layout)

        # Recent co-authors section
        recent_label = QLabel("Recent Co-authors")
        recent_label.setStyleSheet("font-weight: bold; margin-top: 8px;")
        layout.addWidget(recent_label)

        self._recent_list = QListWidget()
        self._recent_list.itemClicked.connect(self._on_recent_clicked)
        layout.addWidget(self._recent_list)

    def _load_recent(self):
        """Load recent co-authors from QSettings."""
        settings = QSettings()
        raw = settings.value("recent_coauthors", []) or []
        # QSettings may return a list of dicts or a JSON string depending on
        # platform; normalise both cases.
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                raw = []
        self._recent_list.clear()
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            name = entry.get("name", "")
            email = entry.get("email", "")
            if name and email:
                item = QListWidgetItem(f"{name} <{email}>")
                item.setData(Qt.ItemDataRole.UserRole, entry)
                self._recent_list.addItem(item)

    def _save_recent(self, name: str, email: str):
        """Add a co-author to the recent list and persist via QSettings."""
        settings = QSettings()
        raw = settings.value("recent_coauthors", []) or []
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                raw = []

        new_entry = {"name": name, "email": email}
        # Remove duplicate if present
        raw = [e for e in raw if not (isinstance(e, dict) and e.get("name") == name and e.get("email") == email)]
        raw.insert(0, new_entry)
        raw = raw[:MAX_RECENT_COAUTHORS]
        settings.setValue("recent_coauthors", raw)

    @Slot()
    def _on_add(self):
        """Validate fields, emit signal, save to recent, and accept dialog."""
        name = self._name_edit.text().strip()
        email = self._email_edit.text().strip()
        if not name or not email:
            return
        self._save_recent(name, email)
        self.coauthor_selected.emit(name, email)
        self.accept()

    @Slot(QListWidgetItem)
    def _on_recent_clicked(self, item: QListWidgetItem):
        """Fill name and email fields from the clicked recent entry."""
        data = item.data(Qt.ItemDataRole.UserRole)
        if data:
            self._name_edit.setText(data.get("name", ""))
            self._email_edit.setText(data.get("email", ""))
