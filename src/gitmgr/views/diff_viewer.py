"""Diff viewer widget with per-hunk and per-line stage/unstage controls."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QTextCharFormat
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.datatypes import DiffFileInfo, DiffHunkInfo
from gitmgr.syntax.diff_highlighter import DiffHighlighter


class HunkWidget(QWidget):
    """Displays a single diff hunk with stage/unstage controls.

    Supports both hunk-level (stage all lines) and line-level
    (stage selected lines) operations.
    """

    action_clicked = Signal(int)  # hunk_index (stage/unstage entire hunk)
    lines_action_clicked = Signal(int, object)  # hunk_index, set[int] of line indices

    def __init__(self, hunk: DiffHunkInfo, hunk_index: int, is_staged: bool, parent=None):
        super().__init__(parent)
        self._hunk_index = hunk_index
        self._is_staged = is_staged
        self._line_checkboxes: list[tuple[int, QCheckBox]] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Header row with hunk header and action buttons
        header = QHBoxLayout()
        header.setContentsMargins(4, 2, 4, 2)

        header_label = QLabel(hunk.header.strip())
        header_label.setStyleSheet(
            "color: #0366d6; font-family: Menlo, Consolas, 'DejaVu Sans Mono'; font-size: 11px;"
        )
        header.addWidget(header_label)
        header.addStretch()

        # "Stage/Unstage Selected Lines" button
        lines_text = "Unstage Lines" if is_staged else "Stage Lines"
        self._lines_btn = QPushButton(lines_text)
        self._lines_btn.setFixedHeight(22)
        self._lines_btn.setStyleSheet("font-size: 11px; padding: 0 8px;")
        self._lines_btn.clicked.connect(self._on_lines_action)
        self._lines_btn.setEnabled(False)
        header.addWidget(self._lines_btn)

        # "Stage/Unstage Hunk" button
        action_text = "Unstage Hunk" if is_staged else "Stage Hunk"
        btn = QPushButton(action_text)
        btn.setFixedHeight(22)
        btn.setStyleSheet("font-size: 11px; padding: 0 8px;")
        btn.clicked.connect(lambda: self.action_clicked.emit(self._hunk_index))
        header.addWidget(btn)

        layout.addLayout(header)

        # Hunk lines with checkboxes on changed lines
        mono_font = QFont("Menlo", 12)
        mono_font.setStyleHint(QFont.StyleHint.Monospace)
        mono_font.setFamilies(["Menlo", "Consolas", "DejaVu Sans Mono"])

        for i, line in enumerate(hunk.lines):
            origin = line.origin
            content = line.content.rstrip("\n")

            if origin in (">", "<"):
                row = self._make_context_row(
                    "\\ No newline at end of file", mono_font
                )
                layout.addWidget(row)
                continue

            if origin not in ("+", "-", " "):
                continue

            if origin in ("+", "-"):
                row, cb = self._make_selectable_row(
                    i, origin, content, mono_font
                )
                layout.addWidget(row)
            else:
                row = self._make_context_row(f" {content}", mono_font)
                layout.addWidget(row)

    def _make_selectable_row(
        self, line_idx: int, origin: str, content: str, font: QFont
    ) -> tuple[QWidget, QCheckBox]:
        """Create a row with a checkbox for a changed line."""
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(0)

        cb = QCheckBox()
        cb.setFixedWidth(20)
        cb.toggled.connect(self._update_lines_button)
        row_layout.addWidget(cb)

        label = QLabel(f"{origin}{content}")
        label.setFont(font)
        label.setTextFormat(Qt.TextFormat.PlainText)

        if origin == "+":
            label.setStyleSheet(
                "background-color: #e6ffec; color: #24292e; padding: 0 4px;"
            )
        elif origin == "-":
            label.setStyleSheet(
                "background-color: #ffebe9; color: #24292e; padding: 0 4px;"
            )

        row_layout.addWidget(label, stretch=1)

        self._line_checkboxes.append((line_idx, cb))
        return row, cb

    def _make_context_row(self, text: str, font: QFont) -> QWidget:
        """Create a non-selectable context row."""
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(0)

        spacer = QWidget()
        spacer.setFixedWidth(20)
        row_layout.addWidget(spacer)

        label = QLabel(text)
        label.setFont(font)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setStyleSheet("color: #6a737d; padding: 0 4px;")
        row_layout.addWidget(label, stretch=1)
        return row

    def _update_lines_button(self):
        """Enable/disable the lines action button based on selection."""
        any_checked = any(cb.isChecked() for _, cb in self._line_checkboxes)
        self._lines_btn.setEnabled(any_checked)

    def _on_lines_action(self):
        """Emit signal with selected line indices."""
        selected = {idx for idx, cb in self._line_checkboxes if cb.isChecked()}
        if selected:
            self.lines_action_clicked.emit(self._hunk_index, selected)


class DiffViewer(QWidget):
    """Displays file diffs with per-hunk and per-line stage/unstage controls.

    Signals:
        stage_hunk_requested(int): Emitted when user clicks stage on a hunk.
        unstage_hunk_requested(int): Emitted when user clicks unstage on a hunk.
        stage_lines_requested(int, object): Hunk index + set of line indices.
        unstage_lines_requested(int, object): Hunk index + set of line indices.
    """

    stage_hunk_requested = Signal(int)
    unstage_hunk_requested = Signal(int)
    stage_lines_requested = Signal(int, object)
    unstage_lines_requested = Signal(int, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_diff: DiffFileInfo | None = None
        self._is_staged_view = False
        self._hunk_widgets: list[HunkWidget] = []
        self._current_hunk_idx: int = -1
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Header with file path
        header = QHBoxLayout()
        self._path_label = QLabel("")
        self._path_label.setStyleSheet("font-weight: bold; padding: 4px;")
        header.addWidget(self._path_label)
        header.addStretch()

        self._mode_label = QLabel("Unified")
        header.addWidget(self._mode_label)
        layout.addLayout(header)

        # Navigation bar
        nav = QHBoxLayout()
        nav.setContentsMargins(4, 0, 4, 0)

        self._hunk_label = QLabel("")
        self._hunk_label.setStyleSheet("color: #6a737d; font-size: 11px;")
        nav.addWidget(self._hunk_label)
        nav.addStretch()

        self._prev_btn = QPushButton("\u25b2 Prev")
        self._prev_btn.setFixedHeight(22)
        self._prev_btn.setFixedWidth(70)
        self._prev_btn.setStyleSheet("font-size: 11px;")
        self._prev_btn.clicked.connect(self._on_prev_hunk)
        self._prev_btn.setEnabled(False)
        nav.addWidget(self._prev_btn)

        self._next_btn = QPushButton("\u25bc Next")
        self._next_btn.setFixedHeight(22)
        self._next_btn.setFixedWidth(70)
        self._next_btn.setStyleSheet("font-size: 11px;")
        self._next_btn.clicked.connect(self._on_next_hunk)
        self._next_btn.setEnabled(False)
        nav.addWidget(self._next_btn)

        layout.addLayout(nav)

        # Scrollable area for hunks
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        layout.addWidget(self._scroll)

        # Container for hunk widgets
        self._hunk_container = QWidget()
        self._hunk_layout = QVBoxLayout(self._hunk_container)
        self._hunk_layout.setContentsMargins(0, 0, 0, 0)
        self._hunk_layout.setSpacing(8)
        self._hunk_layout.addStretch()
        self._scroll.setWidget(self._hunk_container)

        # Fallback for binary/no-change messages
        self._message_label = QLabel("")
        self._message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._message_label.hide()
        layout.addWidget(self._message_label)

    def display_diff(self, diff: DiffFileInfo, is_staged: bool = False):
        """Display a file diff with per-hunk controls."""
        self._current_diff = diff
        self._is_staged_view = is_staged

        path = diff.new_path or diff.old_path or "(unknown)"
        self._path_label.setText(path)

        # Clear existing hunk widgets
        self._clear_hunks()

        if diff.is_binary:
            self._show_message("Binary file differs")
            return

        if not diff.hunks:
            self._show_message("(No changes)")
            return

        self._message_label.hide()
        self._scroll.show()

        for i, hunk in enumerate(diff.hunks):
            widget = HunkWidget(hunk, i, is_staged)
            if is_staged:
                widget.action_clicked.connect(self.unstage_hunk_requested.emit)
                widget.lines_action_clicked.connect(
                    self.unstage_lines_requested.emit
                )
            else:
                widget.action_clicked.connect(self.stage_hunk_requested.emit)
                widget.lines_action_clicked.connect(
                    self.stage_lines_requested.emit
                )
            # Insert before the stretch
            self._hunk_layout.insertWidget(
                self._hunk_layout.count() - 1, widget
            )
            self._hunk_widgets.append(widget)

        self._current_hunk_idx = 0 if self._hunk_widgets else -1
        self._update_nav_state()

    def clear(self):
        """Clear the diff display."""
        self._current_diff = None
        self._path_label.setText("")
        self._clear_hunks()
        self._message_label.hide()

    def _clear_hunks(self):
        """Remove all hunk widgets."""
        self._hunk_widgets.clear()
        self._current_hunk_idx = -1
        while self._hunk_layout.count() > 1:  # Keep the stretch
            item = self._hunk_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._update_nav_state()

    def _show_message(self, text: str):
        """Show a message instead of hunks."""
        self._scroll.hide()
        self._message_label.setText(text)
        self._message_label.show()
        self._update_nav_state()

    # ── Hunk navigation ─────────────────────────────────────────────

    def _on_prev_hunk(self):
        """Scroll to the previous hunk."""
        if self._current_hunk_idx > 0:
            self._current_hunk_idx -= 1
            self._scroll_to_current_hunk()

    def _on_next_hunk(self):
        """Scroll to the next hunk."""
        if self._current_hunk_idx < len(self._hunk_widgets) - 1:
            self._current_hunk_idx += 1
            self._scroll_to_current_hunk()

    def _scroll_to_current_hunk(self):
        """Scroll to make the current hunk visible."""
        if 0 <= self._current_hunk_idx < len(self._hunk_widgets):
            widget = self._hunk_widgets[self._current_hunk_idx]
            self._scroll.ensureWidgetVisible(widget, 0, 50)
        self._update_nav_state()

    def _update_nav_state(self):
        """Update navigation button states and hunk counter label."""
        count = len(self._hunk_widgets)
        if count == 0:
            self._hunk_label.setText("")
            self._prev_btn.setEnabled(False)
            self._next_btn.setEnabled(False)
            return

        idx = self._current_hunk_idx
        self._hunk_label.setText(f"Hunk {idx + 1}/{count}")
        self._prev_btn.setEnabled(idx > 0)
        self._next_btn.setEnabled(idx < count - 1)

    @property
    def current_diff(self) -> DiffFileInfo | None:
        return self._current_diff

    @property
    def current_file_path(self) -> str | None:
        """Get the file path of the current diff."""
        if self._current_diff is None:
            return None
        return self._current_diff.new_path or self._current_diff.old_path
