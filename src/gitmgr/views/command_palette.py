"""Command palette for quick keyboard-driven action access."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

# Mode constants for palette search behavior
MODE_COMMAND = "command"
MODE_BRANCH = "branch"
MODE_COMMIT = "commit"
MODE_FILE = "file"


@dataclass
class PaletteCommand:
    """A command registered in the palette."""

    name: str
    description: str
    callback: Callable
    shortcut: str = ""
    category: str = "General"
    requires_repo: bool = True


class CommandPalette(QDialog):
    """Quick action launcher with fuzzy matching and multi-mode search.

    Activated via Cmd/Ctrl+Shift+P. Shows a filterable list of
    all registered commands and executes the selected one.

    Mode prefixes:
        (none) or ``>``: Command actions (default)
        ``@``: Branch/tag search
        ``#``: Commit message search
        ``:``: Working tree file path search

    Signals:
        command_executed(str): Emitted with command name after execution.
        branch_selected(str): Emitted with branch name when selected.
        commit_selected(str): Emitted with commit OID when selected.
        file_selected(str): Emitted with file path when selected.
    """

    command_executed = Signal(str)
    branch_selected = Signal(str)
    commit_selected = Signal(str)
    file_selected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._commands: list[PaletteCommand] = []
        self._has_repo = False
        self._branches: list[str] = []
        self._commits: list[tuple[str, str]] = []
        self._files: list[str] = []
        self._mode = MODE_COMMAND
        self._setup_ui()

    def _setup_ui(self):
        self.setWindowTitle("Command Palette")
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Popup
        )
        self.setMinimumWidth(500)
        self.setMaximumHeight(400)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)

        # Search input
        self._input = QLineEdit()
        self._input.setPlaceholderText("Type a command...")
        self._input.setStyleSheet(
            "QLineEdit { padding: 8px; font-size: 14px; "
            "border: 1px solid #ccc; border-radius: 4px; }"
        )
        self._input.textChanged.connect(self._on_filter_changed)
        layout.addWidget(self._input)

        # Mode indicator label
        self._mode_label = QLabel("")
        self._mode_label.setStyleSheet(
            "color: #6a737d; font-size: 11px; font-weight: bold; padding: 2px 4px;"
        )
        self._mode_label.hide()
        layout.addWidget(self._mode_label)

        # Results list
        self._list = QListWidget()
        self._list.setAlternatingRowColors(True)
        self._list.setStyleSheet(
            "QListWidget { border: 1px solid #ccc; border-radius: 4px; }"
            "QListWidget::item { padding: 6px 8px; }"
            "QListWidget::item:selected { background-color: #0366d6; "
            "color: white; }"
        )
        font = QFont()
        font.setPointSize(12)
        self._list.setFont(font)
        self._list.itemActivated.connect(self._on_item_activated)
        layout.addWidget(self._list)

        # Hint label
        self._hint = QLabel("Enter to execute | Esc to close")
        self._hint.setStyleSheet("color: #6a737d; font-size: 11px;")
        self._hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._hint)

    def register(self, command: PaletteCommand):
        """Register a command in the palette."""
        self._commands.append(command)

    def register_commands(self, commands: list[PaletteCommand]):
        """Register multiple commands at once."""
        self._commands.extend(commands)

    def set_has_repo(self, has_repo: bool):
        """Update whether a repository is currently open."""
        self._has_repo = has_repo

    def set_branches(self, branches: list[str]):
        """Set branch/tag names for @ mode."""
        self._branches = branches

    def set_commits(self, commits: list[tuple[str, str]]):
        """Set commit (oid, message) pairs for # mode."""
        self._commits = commits

    def set_files(self, files: list[str]):
        """Set working tree file paths for : mode."""
        self._files = files

    def show_palette(self):
        """Show the palette, centered on the parent window."""
        self._input.clear()
        self._mode = MODE_COMMAND
        self._mode_label.hide()
        self._populate_list("")
        self._list.setCurrentRow(0)

        # Position over parent
        if self.parent():
            parent_rect = self.parent().geometry()
            x = parent_rect.x() + (parent_rect.width() - self.width()) // 2
            y = parent_rect.y() + 80
            self.move(x, y)

        self.show()
        self._input.setFocus()

    def keyPressEvent(self, event):
        """Handle keyboard navigation."""
        key = event.key()

        if key == Qt.Key.Key_Escape:
            self.close()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            current = self._list.currentItem()
            if current:
                self._on_item_activated(current)
        elif key == Qt.Key.Key_Down:
            row = self._list.currentRow()
            if row < self._list.count() - 1:
                self._list.setCurrentRow(row + 1)
        elif key == Qt.Key.Key_Up:
            row = self._list.currentRow()
            if row > 0:
                self._list.setCurrentRow(row - 1)
        else:
            super().keyPressEvent(event)

    @Slot(str)
    def _on_filter_changed(self, text: str):
        """Filter results based on query text and mode prefix."""
        if text.startswith("@"):
            self._mode = MODE_BRANCH
            self._mode_label.setText("Branches & Tags")
            self._mode_label.show()
            self._populate_branches(text[1:].strip())
        elif text.startswith("#"):
            self._mode = MODE_COMMIT
            self._mode_label.setText("Commits")
            self._mode_label.show()
            self._populate_commits(text[1:].strip())
        elif text.startswith(":"):
            self._mode = MODE_FILE
            self._mode_label.setText("Files")
            self._mode_label.show()
            self._populate_files(text[1:].strip())
        else:
            self._mode = MODE_COMMAND
            self._mode_label.hide()
            query = text.lstrip(">").strip()
            self._populate_list(query)

        if self._list.count() > 0:
            self._list.setCurrentRow(0)

    def _populate_list(self, query: str):
        """Populate the command list based on the query."""
        self._list.clear()
        query_lower = query.lower().strip()

        scored: list[tuple[int, PaletteCommand]] = []
        for cmd in self._commands:
            if cmd.requires_repo and not self._has_repo:
                continue
            if not query_lower:
                scored.append((0, cmd))
                continue
            score = self._fuzzy_score(query_lower, cmd.name.lower())
            if score >= 0:
                scored.append((score, cmd))
            elif query_lower in cmd.description.lower():
                scored.append((1000, cmd))
            elif query_lower in cmd.category.lower():
                scored.append((2000, cmd))

        # Sort by score (lower is better)
        scored.sort(key=lambda x: x[0])

        for _, cmd in scored:
            label = cmd.name
            if cmd.shortcut:
                label = f"{cmd.name}    [{cmd.shortcut}]"
            item = QListWidgetItem(label)
            item.setToolTip(cmd.description)
            item.setData(Qt.ItemDataRole.UserRole, cmd)
            self._list.addItem(item)

    def _populate_branches(self, query: str):
        """Populate the list with matching branch/tag names."""
        self._list.clear()
        query_lower = query.lower()
        for name in self._branches:
            if not query_lower or query_lower in name.lower():
                item = QListWidgetItem(name)
                item.setData(Qt.ItemDataRole.UserRole, ("branch", name))
                self._list.addItem(item)

    def _populate_commits(self, query: str):
        """Populate the list with matching commits."""
        self._list.clear()
        query_lower = query.lower()
        for oid, message in self._commits[:200]:
            if not query_lower or query_lower in message.lower() or query_lower in oid.lower():
                label = f"{oid[:8]}  {message[:80]}"
                item = QListWidgetItem(label)
                item.setData(Qt.ItemDataRole.UserRole, ("commit", oid))
                self._list.addItem(item)

    def _populate_files(self, query: str):
        """Populate the list with matching file paths."""
        self._list.clear()
        query_lower = query.lower()
        for path in self._files:
            if not query_lower or query_lower in path.lower():
                item = QListWidgetItem(path)
                item.setData(Qt.ItemDataRole.UserRole, ("file", path))
                self._list.addItem(item)

    @staticmethod
    def _fuzzy_score(query: str, target: str) -> int:
        """Simple fuzzy matching score. Returns -1 if no match.

        Lower score = better match. Consecutive matches score lower.
        """
        qi = 0
        score = 0
        last_match = -2

        for ti, ch in enumerate(target):
            if qi < len(query) and ch == query[qi]:
                # Bonus for consecutive matches
                if ti == last_match + 1:
                    score += ti
                else:
                    score += ti * 2
                last_match = ti
                qi += 1

        if qi == len(query):
            return score
        return -1

    @Slot(QListWidgetItem)
    def _on_item_activated(self, item: QListWidgetItem):
        """Execute the selected command or emit the appropriate signal."""
        data = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(data, PaletteCommand):
            self.close()
            data.callback()
            self.command_executed.emit(data.name)
        elif isinstance(data, tuple):
            kind, value = data
            self.close()
            if kind == "branch":
                self.branch_selected.emit(value)
            elif kind == "commit":
                self.commit_selected.emit(value)
            elif kind == "file":
                self.file_selected.emit(value)
