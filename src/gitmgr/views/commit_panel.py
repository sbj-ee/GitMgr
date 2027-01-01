"""Commit message editor and commit action panel."""

from __future__ import annotations

import datetime

from PySide6.QtCore import QEvent, QSettings, Qt, Signal, Slot
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from gitmgr.utils.settings import SettingsManager
from gitmgr.utils.constants import apply_compact_layout

MAX_MESSAGE_HISTORY = 20


class CommitPanel(QWidget):
    """Commit message editor with commit and amend buttons.

    Signals:
        commit_requested(str, bool): message, is_amend
    """

    commit_requested = Signal(str, bool)
    amend_toggled = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._branch_name = ""
        self._author_name = ""
        self._busy = False
        self._setup_ui()
        self._load_message_history()
        self._load_templates()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        apply_compact_layout(layout)

        label = QLabel("Commit Message")
        label.setStyleSheet("font-weight: bold;")
        layout.addWidget(label)

        # Template dropdown
        self._template_combo = QComboBox()
        self._template_combo.setPlaceholderText("Use template...")
        self._template_combo.setMaxVisibleItems(10)
        self._template_combo.activated.connect(self._on_template_selected)
        self._template_combo.hide()

        # Recent message history dropdown
        self._history_combo = QComboBox()
        self._history_combo.setPlaceholderText("Recent messages...")
        self._history_combo.setMaxVisibleItems(10)
        self._history_combo.activated.connect(self._on_history_selected)
        self._history_combo.hide()

        # Both pickers share one row, shown only when either has items.
        self._picker_row = QWidget()
        picker_layout = QHBoxLayout(self._picker_row)
        picker_layout.setContentsMargins(0, 0, 0, 0)
        picker_layout.addWidget(self._history_combo, stretch=1)
        picker_layout.addWidget(self._template_combo, stretch=1)
        self._picker_row.hide()
        layout.addWidget(self._picker_row)

        self._message_edit = QPlainTextEdit()
        self._message_edit.setPlaceholderText(
            "Enter commit message...\n\n"
            "First line is the subject (keep under 72 chars).\n"
            "Add a blank line then a longer description."
        )
        # About three lines at minimum, so the message is never crushed.
        line = self._message_edit.fontMetrics().lineSpacing()
        self._message_edit.setMinimumHeight(line * 3 + 12)
        self._message_edit.textChanged.connect(self._on_text_changed)
        layout.addWidget(self._message_edit)

        # Character counter for subject line
        self._subject_limit = SettingsManager().commit_subject_limit
        self._char_counter = QLabel(f"0/{self._subject_limit}")
        self._char_counter.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._char_counter.setStyleSheet("color: #28a745; font-size: 11px;")
        layout.addWidget(self._char_counter)

        # Action bar
        actions = QHBoxLayout()

        self._amend_check = QCheckBox("Amend")
        self._amend_check.setToolTip("Amend the last commit")
        self._amend_check.toggled.connect(self.amend_toggled)
        actions.addWidget(self._amend_check)

        self._gitmoji_btn = QPushButton("😀")
        self._gitmoji_btn.setFixedWidth(32)
        self._gitmoji_btn.setToolTip("Insert gitmoji prefix")
        self._gitmoji_btn.clicked.connect(self._on_show_gitmoji_picker)
        actions.addWidget(self._gitmoji_btn)

        self._coauthor_btn = QPushButton("Co-author")
        self._coauthor_btn.setFixedWidth(95)
        self._coauthor_btn.setToolTip("Add co-author trailer")
        self._coauthor_btn.clicked.connect(self._on_show_coauthor_dialog)
        actions.addWidget(self._coauthor_btn)

        actions.addStretch()

        self._commit_btn = QPushButton("Commit")
        self._commit_btn.setToolTip("Commit (Ctrl+Enter)")
        self._commit_btn.setEnabled(False)
        self._commit_btn.setDefault(True)
        self._commit_btn.clicked.connect(self._on_commit)
        actions.addWidget(self._commit_btn)

        layout.addLayout(actions)

        # Ctrl+Enter shortcut to commit from the message editor
        self._message_edit.installEventFilter(self)

    def _load_message_history(self):
        """Load recent commit messages from QSettings."""
        settings = QSettings()
        messages = settings.value("commit_messages", []) or []
        self._history_combo.clear()
        for msg in messages:
            # Show first line as display text, store full message as data
            first_line = msg.split("\n")[0][:80]
            self._history_combo.addItem(first_line, userData=msg)
        self._history_combo.setCurrentIndex(-1)
        self._history_combo.setVisible(self._history_combo.count() > 0)
        self._update_picker_row()

    def _save_message_to_history(self, message: str):
        """Save a commit message to the history list."""
        settings = QSettings()
        messages = settings.value("commit_messages", []) or []
        # Remove duplicate if present
        messages = [m for m in messages if m != message]
        messages.insert(0, message)
        messages = messages[:MAX_MESSAGE_HISTORY]
        settings.setValue("commit_messages", messages)
        self._load_message_history()

    def eventFilter(self, obj, event):
        """Intercept Ctrl+Enter in the message editor to trigger commit."""
        if (
            obj is self._message_edit
            and event.type() == QEvent.Type.KeyPress
            and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and event.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            self._on_commit()
            return True
        return super().eventFilter(obj, event)

    @Slot(int)
    def _on_history_selected(self, index: int):
        """Populate the text edit with the selected historical message."""
        if index < 0:
            return
        message = self._history_combo.itemData(index)
        if message:
            self._message_edit.setPlainText(message)

    @Slot()
    def _on_text_changed(self):
        text = self._message_edit.toPlainText()
        has_text = bool(text.strip())
        self._commit_btn.setEnabled(has_text and not self._busy)

        # Update subject line character counter
        first_line = text.split("\n")[0]
        count = len(first_line)
        limit = self._subject_limit
        self._char_counter.setText(f"{count}/{limit}")
        if count <= limit:
            color = "#28a745"
        elif count <= limit + 22:
            color = "#e8a230"
        else:
            color = "#d73a49"
        self._char_counter.setStyleSheet(f"color: {color}; font-size: 11px;")

    @Slot()
    def _on_commit(self):
        message = self._message_edit.toPlainText().strip()
        if message and not self._busy:
            self._save_message_to_history(message)
            is_amend = self._amend_check.isChecked()
            self.commit_requested.emit(message, is_amend)

    @Slot()
    def _on_show_gitmoji_picker(self):
        from gitmgr.views.gitmoji_picker import GitmojiPicker

        picker = GitmojiPicker(self)
        picker.emoji_selected.connect(self._on_gitmoji_selected)
        picker.exec()

    @Slot(str, str)
    def _on_gitmoji_selected(self, emoji: str, code: str):
        cursor = self._message_edit.textCursor()
        cursor.movePosition(cursor.MoveOperation.Start)
        cursor.insertText(f"{emoji} ")
        self._message_edit.setTextCursor(cursor)

    @Slot()
    def _on_show_coauthor_dialog(self):
        from gitmgr.views.coauthor_dialog import CoauthorDialog

        dialog = CoauthorDialog(self)
        dialog.coauthor_selected.connect(self._on_coauthor_selected)
        dialog.exec()

    @Slot(str, str)
    def _on_coauthor_selected(self, name: str, email: str):
        trailer = f"Co-authored-by: {name} <{email}>"
        current = self._message_edit.toPlainText()
        if current.endswith("\n"):
            self._message_edit.setPlainText(current + trailer)
        else:
            self._message_edit.setPlainText(current + f"\n\n{trailer}")

    def set_busy(self, busy: bool):
        """Block a second commit while one is running in the background."""
        self._busy = busy
        self._message_edit.setReadOnly(busy)
        self._amend_check.setEnabled(not busy)
        self._commit_btn.setText("Committing…" if busy else "Commit")
        self._commit_btn.setEnabled(not busy and bool(self.message))

    def clear_message(self):
        """Clear the message editor after a successful commit."""
        self._message_edit.clear()
        self._amend_check.setChecked(False)

    def set_amend_message(self, message: str):
        """Pre-fill with the last commit message for amending."""
        self._message_edit.setPlainText(message)
        self._amend_check.setChecked(True)

    @property
    def message(self) -> str:
        return self._message_edit.toPlainText().strip()

    @property
    def is_amend(self) -> bool:
        return self._amend_check.isChecked()

    def set_message_draft(self, text: str):
        """Set the message editor text (for restoring tab state)."""
        self._message_edit.setPlainText(text)

    def set_branch_name(self, name: str):
        """Set the current branch name for template variable expansion."""
        self._branch_name = name

    def set_author_name(self, name: str):
        """Set the author name for template variable expansion."""
        self._author_name = name

    def _load_templates(self):
        """Load commit templates from settings."""
        settings = SettingsManager()
        templates = settings.commit_templates
        self._template_combo.clear()
        for tmpl in templates:
            self._template_combo.addItem(tmpl.get("name", ""), userData=tmpl)
        self._template_combo.setCurrentIndex(-1)
        self._template_combo.setVisible(self._template_combo.count() > 0)
        self._update_picker_row()

    def preferred_height(self) -> int:
        """Starting height below the file lists: everything the panel needs,
        with room for about five lines of message."""
        line = self._message_edit.fontMetrics().lineSpacing()
        return self.minimumSizeHint().height() + line * 2

    def _update_picker_row(self):
        row = getattr(self, "_picker_row", None)
        if row is not None:
            row.setVisible(
                self._history_combo.count() > 0 or self._template_combo.count() > 0
            )

    @Slot(int)
    def _on_template_selected(self, index: int):
        """Apply the selected template to the message editor."""
        if index < 0:
            return
        tmpl = self._template_combo.itemData(index)
        if tmpl:
            content = self._expand_template(tmpl.get("content", ""))
            self._message_edit.setPlainText(content)

    def _expand_template(self, content: str) -> str:
        """Expand template variables: {branch}, {date}, {author}."""
        return content.replace(
            "{branch}", self._branch_name
        ).replace(
            "{date}", datetime.date.today().isoformat()
        ).replace(
            "{author}", self._author_name
        )

    def refresh_templates(self):
        """Reload templates from settings (called after preferences change)."""
        self._load_templates()
