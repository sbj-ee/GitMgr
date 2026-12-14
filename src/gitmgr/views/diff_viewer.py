"""Diff viewer widget with per-hunk and per-line stage/unstage controls."""

from __future__ import annotations

import difflib
import html

from PySide6.QtCore import QEvent, Qt, Signal, Slot
from PySide6.QtGui import QColor, QFont, QKeySequence, QTextCharFormat
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from gitmgr.core.datatypes import DiffFileInfo, DiffHunkInfo, DiffLineInfo
from gitmgr.syntax.code_highlighter import syntax_highlight_line, syntax_highlight_lines
from gitmgr.syntax.diff_highlighter import DiffHighlighter
from gitmgr.utils.constants import mono_font
from gitmgr.utils.theme import get_theme_colors, is_dark_theme


def _btn_ss(color: str | None = None) -> str:
    """Build an inline QPushButton stylesheet matching the current theme.

    Inline setStyleSheet() on a QPushButton overrides the application QSS
    entirely, so we must include color, background, and border to avoid
    falling back to platform defaults (invisible text on dark themes).
    """
    if is_dark_theme():
        fg = color or "#cccccc"
        return (f"font-size: 11px; padding: 0 8px; color: {fg}; "
                "background-color: #3c3c3c; border: 1px solid #3c3c3c; border-radius: 4px;")
    else:
        fg = color or "#24292e"
        return (f"font-size: 11px; padding: 0 8px; color: {fg}; "
                "background-color: #f6f8fa; border: 1px solid #d0d7de; border-radius: 4px;")


def _syntax_hl(content: str, file_path: str) -> str | None:
    """Attempt syntax highlighting for a line of code."""
    if not file_path:
        return None
    return syntax_highlight_line(content, file_path, dark_mode=is_dark_theme())


# ── Word-level diff highlighting ─────────────────────────────────────

def _pair_changed_lines(lines: list[DiffLineInfo]) -> list:
    """Group hunk lines into (context, deletions, additions) runs.

    Returns a list of tuples:
        ("context", [line, ...])
        ("change", [del_lines], [add_lines])
    """
    result = []
    i = 0
    while i < len(lines):
        origin = lines[i].origin
        if origin == " ":
            ctx = []
            while i < len(lines) and lines[i].origin == " ":
                ctx.append(lines[i])
                i += 1
            result.append(("context", ctx))
        elif origin in (">", "<"):
            result.append(("context", [lines[i]]))
            i += 1
        elif origin == "-":
            dels = []
            while i < len(lines) and lines[i].origin == "-":
                dels.append(lines[i])
                i += 1
            adds = []
            while i < len(lines) and lines[i].origin == "+":
                adds.append(lines[i])
                i += 1
            result.append(("change", dels, adds))
        elif origin == "+":
            adds = []
            while i < len(lines) and lines[i].origin == "+":
                adds.append(lines[i])
                i += 1
            result.append(("change", [], adds))
        else:
            i += 1
    return result


def _format_size(num_bytes: int) -> str:
    """Human-readable size, e.g. "43.4 MB"."""
    size = float(num_bytes)
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "bytes" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{num_bytes} bytes"


def _compute_word_diff(old_text: str, new_text: str) -> tuple[str, str]:
    """Compare two lines and return HTML with word-level highlighting.

    Returns (old_html, new_html) with <span> tags around changed segments.
    """
    old_escaped = html.escape(old_text)
    new_escaped = html.escape(new_text)

    sm = difflib.SequenceMatcher(None, old_text, new_text)
    old_parts = []
    new_parts = []

    colors = get_theme_colors()
    del_word = colors["diff_del_word"].name()
    add_word = colors["diff_add_word"].name()

    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        old_seg = html.escape(old_text[i1:i2])
        new_seg = html.escape(new_text[j1:j2])

        if tag == "equal":
            old_parts.append(old_seg)
            new_parts.append(new_seg)
        elif tag == "replace":
            old_parts.append(
                f"<span style='background-color:{del_word};'>{old_seg}</span>"
            )
            new_parts.append(
                f"<span style='background-color:{add_word};'>{new_seg}</span>"
            )
        elif tag == "delete":
            old_parts.append(
                f"<span style='background-color:{del_word};'>{old_seg}</span>"
            )
        elif tag == "insert":
            new_parts.append(
                f"<span style='background-color:{add_word};'>{new_seg}</span>"
            )

    return "".join(old_parts), "".join(new_parts)


def _mono_font() -> QFont:
    """Create the standard monospace font for diff lines."""
    return mono_font()


def _content_label_flags() -> Qt.TextInteractionFlag:
    """Interaction flags for diff line labels that support copy selection."""
    return (
        Qt.TextInteractionFlag.TextSelectableByMouse
        | Qt.TextInteractionFlag.TextSelectableByKeyboard
    )


def _preserve_whitespace(rich_html: str, word_wrap: bool) -> str:
    """Wrap rich text so Qt keeps leading/repeated spaces and tabs.

    Qt's rich-text engine collapses whitespace like HTML does, which
    erased code indentation in diff lines.
    """
    mode = "pre-wrap" if word_wrap else "pre"
    return f"<div style='white-space:{mode};'>{rich_html}</div>"


def _configure_content_label(label: QLabel, word_wrap: bool) -> None:
    """Apply word wrap and text selection to a diff content label."""
    if label.textFormat() == Qt.TextFormat.RichText:
        label.setText(_preserve_whitespace(label.text(), word_wrap))
    label.setWordWrap(word_wrap)
    label.setTextInteractionFlags(_content_label_flags())
    if word_wrap:
        label.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Minimum,
        )


# ── Unified Hunk Widget ─────────────────────────────────────────────

def _parse_hunk_line_numbers(header: str) -> tuple[int, int]:
    """Parse @@ -old_start,count +new_start,count @@ to get starting line numbers."""
    import re
    m = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", header)
    if m:
        return int(m.group(1)), int(m.group(2))
    return 1, 1


class _PinnedHeaderMixin:
    """A hunk header bar (title, checkbox, buttons) that stays in view.

    The bar is not part of the hunk's layout: the layout reserves its
    height, and the bar is positioned over that space. DiffViewer pins it
    to the visible part of the scroll area, so the buttons stay reachable
    when long lines make the hunk much wider than the pane.
    """

    def _install_header_bar(self, header: QHBoxLayout, layout: QVBoxLayout,
                            title: QLabel):
        # The title gives way (clipped, full text in its tooltip) so the
        # buttons always fit in the visible width.
        title.setToolTip(title.text())
        title.setMinimumWidth(1)  # 0 would mean "use the text width"
        title.setSizePolicy(QSizePolicy.Policy.Preferred,
                            QSizePolicy.Policy.Preferred)
        self._header_bar = QWidget(self)
        self._header_bar.setLayout(header)
        # Buttons keep their full labels; the title is what gives way.
        for button in self._header_bar.findChildren(QPushButton):
            button.setMinimumWidth(button.sizeHint().width())
        self._header_h = self._header_bar.sizeHint().height()
        layout.addSpacing(self._header_h)
        self._header_pin: tuple[int, int] | None = None
        self._place_header_bar()

    def pin_header(self, x: int, width: int) -> None:
        """Show the header bar at x (hunk coordinates), width pixels wide."""
        self._header_pin = (max(x, 0), max(width, 0))
        self._place_header_bar()

    def _place_header_bar(self) -> None:
        if self._header_pin is None:
            x, w = 0, self.width()
        else:
            x, w = self._header_pin
        # Never narrower than the buttons need (they'd be clipped).
        w = max(w, self._header_bar.minimumSizeHint().width())
        self._header_bar.setGeometry(x, 0, w, self._header_h)
        self._header_bar.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_header_bar()


class HunkWidget(_PinnedHeaderMixin, QWidget):
    """Displays a single diff hunk with stage/unstage controls.

    Supports both hunk-level (stage all lines) and line-level
    (stage selected lines) operations. Includes word-level highlighting
    for paired -/+ lines.
    """

    action_clicked = Signal(int)  # hunk_index (stage/unstage entire hunk)
    discard_clicked = Signal(int)  # hunk_index (discard hunk from workdir)
    lines_action_clicked = Signal(int, object)  # hunk_index, set[int] of line indices
    discard_lines_clicked = Signal(int, object)  # hunk_index, set[int] of line indices
    hunk_toggled = Signal(int, bool)  # hunk_index, is_checked

    def __init__(self, hunk: DiffHunkInfo, hunk_index: int, is_staged: bool,
                 parent=None, read_only: bool = False,
                 file_path: str = "", word_wrap: bool = False):
        super().__init__(parent)
        self._hunk_index = hunk_index
        self._is_staged = is_staged
        self._file_path = file_path
        self._word_wrap = word_wrap
        self._read_only = read_only
        self._line_checkboxes: list[tuple[int, QCheckBox]] = []
        self._old_start, self._new_start = _parse_hunk_line_numbers(hunk.header)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Header row with hunk header and action buttons
        header = QHBoxLayout()
        header.setContentsMargins(4, 2, 4, 2)

        colors = get_theme_colors()
        hunk_fg = colors["diff_hunk_fg"].name()
        danger_fg = colors["danger_fg"].name()

        header_label = QLabel(hunk.header.strip())
        header_label.setStyleSheet(
            f"color: {hunk_fg}; font-family: Menlo, Consolas, 'DejaVu Sans Mono'; font-size: 11px;"
        )
        header.addWidget(header_label)

        # Hunk-level checkbox for batch selection
        self._hunk_checkbox = None
        if not read_only:
            self._hunk_checkbox = QCheckBox()
            self._hunk_checkbox.setFixedWidth(20)
            self._hunk_checkbox.setToolTip("Select this hunk")
            self._hunk_checkbox.toggled.connect(self._on_hunk_toggled)
            header.addWidget(self._hunk_checkbox)

        header.addStretch()

        if not read_only:
            # "Stage/Unstage Selected Lines" button
            lines_text = "Unstage Lines" if is_staged else "Stage Lines"
            self._lines_btn = QPushButton(lines_text)
            self._lines_btn.setFixedHeight(22)
            self._lines_btn.setStyleSheet(_btn_ss())
            self._lines_btn.clicked.connect(self._on_lines_action)
            self._lines_btn.setEnabled(False)
            header.addWidget(self._lines_btn)

            # "Discard Lines" button (only for unstaged hunks)
            if not is_staged:
                self._discard_lines_btn = QPushButton("Discard Lines")
                self._discard_lines_btn.setFixedHeight(22)
                self._discard_lines_btn.setStyleSheet(_btn_ss(danger_fg))
                self._discard_lines_btn.clicked.connect(
                    self._on_discard_lines_action
                )
                self._discard_lines_btn.setEnabled(False)
                header.addWidget(self._discard_lines_btn)
            else:
                self._discard_lines_btn = None

            # "Discard Hunk" button (only for unstaged hunks)
            if not is_staged:
                discard_btn = QPushButton("Discard Hunk")
                discard_btn.setFixedHeight(22)
                discard_btn.setStyleSheet(_btn_ss(danger_fg))
                discard_btn.clicked.connect(
                    lambda: self.discard_clicked.emit(self._hunk_index)
                )
                header.addWidget(discard_btn)

            # "Stage/Unstage Hunk" button
            action_text = "Unstage Hunk" if is_staged else "Stage Hunk"
            btn = QPushButton(action_text)
            btn.setFixedHeight(22)
            btn.setStyleSheet(_btn_ss())
            btn.clicked.connect(lambda: self.action_clicked.emit(self._hunk_index))
            header.addWidget(btn)
        else:
            self._lines_btn = None

        self._install_header_bar(header, layout, header_label)

        # Render lines with word-level highlighting
        font = _mono_font()
        groups = _pair_changed_lines(hunk.lines)

        if read_only and not word_wrap:
            # Fast path: no per-line checkboxes are needed, so render the
            # whole hunk as three text columns instead of ~5 widgets per
            # line (large commits took about a second to show).
            self._build_read_only_body(groups, font, layout)
            return

        # Build a line_index lookup for original positions
        line_map = {id(line): i for i, line in enumerate(hunk.lines)}

        # Track line numbers
        old_ln = self._old_start
        new_ln = self._new_start

        for group in groups:
            if group[0] == "context":
                for line in group[1]:
                    content = line.content.rstrip("\n")
                    if line.origin in (">", "<"):
                        row = self._make_context_row(
                            "\\ No newline at end of file", font,
                            old_ln_str="", new_ln_str="",
                        )
                    else:
                        row = self._make_context_row(
                            f" {content}", font,
                            old_ln_str=str(old_ln), new_ln_str=str(new_ln),
                        )
                        old_ln += 1
                        new_ln += 1
                    layout.addWidget(row)
            else:  # "change"
                dels = group[1]
                adds = group[2]
                # Pair deletions and additions for word-level diff
                max_len = max(len(dels), len(adds))
                for j in range(max_len):
                    if j < len(dels) and j < len(adds):
                        # Paired lines — compute word diff
                        del_content = dels[j].content.rstrip("\n")
                        add_content = adds[j].content.rstrip("\n")
                        old_html, new_html = _compute_word_diff(
                            del_content, add_content
                        )
                        del_idx = line_map[id(dels[j])]
                        add_idx = line_map[id(adds[j])]
                        row_del = self._make_highlighted_row(
                            del_idx, "-", old_html, font, is_del=True,
                            old_ln_str=str(old_ln), new_ln_str="",
                        )
                        old_ln += 1
                        layout.addWidget(row_del)
                        row_add = self._make_highlighted_row(
                            add_idx, "+", new_html, font, is_del=False,
                            old_ln_str="", new_ln_str=str(new_ln),
                        )
                        new_ln += 1
                        layout.addWidget(row_add)
                    elif j < len(dels):
                        del_idx = line_map[id(dels[j])]
                        content = dels[j].content.rstrip("\n")
                        row, _ = self._make_selectable_row(
                            del_idx, "-", content, font,
                            old_ln_str=str(old_ln), new_ln_str="",
                        )
                        old_ln += 1
                        layout.addWidget(row)
                    else:
                        add_idx = line_map[id(adds[j])]
                        content = adds[j].content.rstrip("\n")
                        row, _ = self._make_selectable_row(
                            add_idx, "+", content, font,
                            old_ln_str="", new_ln_str=str(new_ln),
                        )
                        new_ln += 1
                        layout.addWidget(row)

    def _build_read_only_body(self, groups, font: QFont, layout: QVBoxLayout):
        """Render a read-only hunk as old/new line-number columns plus one
        rich-text code column.

        All three columns are rich text with one block per line, built the
        same way, so their rows line up exactly.
        """
        colors = get_theme_colors()
        styles = {
            "+": (colors["diff_add_bg"].name(), colors["diff_add_fg"].name()),
            "-": (colors["diff_del_bg"].name(), colors["diff_del_fg"].name()),
        }
        ctx_fg = colors["diff_context_fg"].name()
        dark = is_dark_theme()

        old_col: list[str] = []
        new_col: list[str] = []
        code_col: list[str] = []
        old_ln, new_ln = self._old_start, self._new_start

        def run_html(contents: list[str]) -> tuple[list[str], bool]:
            hl = syntax_highlight_lines(contents, self._file_path, dark)
            if hl is not None:
                return hl, True
            return [html.escape(c) for c in contents], False

        def add(origin: str, body_html: str, old: str, new: str, plain_ctx=False):
            old_col.append(old or "&nbsp;")
            new_col.append(new or "&nbsp;")
            if origin in styles:
                bg, fg = styles[origin]
                style = f"background-color:{bg}; color:{fg};"
            elif plain_ctx:
                style = f"color:{ctx_fg};"
            else:
                style = ""
            code_col.append(f"<div style='{style}'>{origin}{body_html}</div>")

        for group in groups:
            if group[0] == "context":
                normal = [ln for ln in group[1] if ln.origin not in (">", "<")]
                bodies, colored = run_html([ln.content.rstrip("\n") for ln in normal])
                it = iter(bodies)
                for line in group[1]:
                    if line.origin in (">", "<"):
                        add("", html.escape("\\ No newline at end of file"),
                            "", "", plain_ctx=True)
                        continue
                    add(" ", next(it), str(old_ln), str(new_ln),
                        plain_ctx=not colored)
                    old_ln += 1
                    new_ln += 1
                continue

            # Same order as the editable view: paired -/+ lines interleaved
            # (with word-level highlighting), then any unpaired remainder.
            dels, adds = group[1], group[2]
            n_pairs = min(len(dels), len(adds))
            del_rest, _ = run_html([d.content.rstrip("\n") for d in dels[n_pairs:]])
            add_rest, _ = run_html([a.content.rstrip("\n") for a in adds[n_pairs:]])
            for j in range(max(len(dels), len(adds))):
                if j < n_pairs:
                    old_html, new_html = _compute_word_diff(
                        dels[j].content.rstrip("\n"), adds[j].content.rstrip("\n"),
                    )
                    add("-", old_html, str(old_ln), "")
                    old_ln += 1
                    add("+", new_html, "", str(new_ln))
                    new_ln += 1
                elif j < len(dels):
                    add("-", del_rest[j - n_pairs], str(old_ln), "")
                    old_ln += 1
                else:
                    add("+", add_rest[j - n_pairs], "", str(new_ln))
                    new_ln += 1

        def column(rows: list[str], align: str) -> QLabel:
            label = QLabel(
                "<div style='white-space:pre;'>"
                + "".join(
                    r if r.startswith("<div") else
                    f"<div style='text-align:{align};'>{r}</div>"
                    for r in rows
                )
                + "</div>"
            )
            label.setFont(font)
            label.setTextFormat(Qt.TextFormat.RichText)
            label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            return label

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        for col in (old_col, new_col):
            lbl = column(col, "right")
            lbl.setFixedWidth(40)
            lbl.setStyleSheet("color: #8b949e; padding: 0 2px;")
            body.addWidget(lbl, alignment=Qt.AlignmentFlag.AlignTop)
        code = column(code_col, "left")
        code.setStyleSheet("padding: 0 4px;")
        code.setTextInteractionFlags(_content_label_flags())
        self._code_label = code
        body.addWidget(code, stretch=1, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addLayout(body)

    @staticmethod
    def _make_ln_label(text: str, font: QFont) -> QLabel:
        """Create a muted line number label."""
        lbl = QLabel(text)
        lbl.setFont(font)
        lbl.setFixedWidth(40)
        lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lbl.setStyleSheet("color: #8b949e; padding: 0 2px; font-size: 10px;")
        return lbl

    def _make_highlighted_row(
        self, line_idx: int, origin: str, content_html: str,
        font: QFont, is_del: bool,
        old_ln_str: str = "", new_ln_str: str = "",
    ) -> QWidget:
        """Create a row with word-level highlighted HTML content."""
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(0)

        row_layout.addWidget(self._make_ln_label(old_ln_str, font))
        row_layout.addWidget(self._make_ln_label(new_ln_str, font))

        cb = self._add_line_selector(row_layout)

        label = QLabel(f"{origin}{content_html}")
        label.setFont(font)
        label.setTextFormat(Qt.TextFormat.RichText)

        colors = get_theme_colors()
        if is_del:
            bg = colors["diff_del_bg"].name()
            fg = colors["diff_del_fg"].name()
        else:
            bg = colors["diff_add_bg"].name()
            fg = colors["diff_add_fg"].name()
        label.setStyleSheet(f"background-color: {bg}; color: {fg}; padding: 0 4px;")

        _configure_content_label(label, self._word_wrap)
        row_layout.addWidget(label, stretch=1)
        if cb is not None:
            self._line_checkboxes.append((line_idx, cb))
        return row

    def _make_selectable_row(
        self, line_idx: int, origin: str, content: str, font: QFont,
        old_ln_str: str = "", new_ln_str: str = "",
    ) -> tuple[QWidget, QCheckBox | None]:
        """Create a row with a checkbox for a changed line."""
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(0)

        row_layout.addWidget(self._make_ln_label(old_ln_str, font))
        row_layout.addWidget(self._make_ln_label(new_ln_str, font))

        cb = self._add_line_selector(row_layout)

        # Attempt syntax highlighting
        highlighted = _syntax_hl(content, self._file_path)
        if highlighted:
            label = QLabel(f"{origin}{highlighted}")
            label.setFont(font)
            label.setTextFormat(Qt.TextFormat.RichText)
        else:
            label = QLabel(f"{origin}{content}")
            label.setFont(font)
            label.setTextFormat(Qt.TextFormat.PlainText)

        colors = get_theme_colors()
        if origin == "+":
            bg = colors["diff_add_bg"].name()
            fg = colors["diff_add_fg"].name()
            label.setStyleSheet(f"background-color: {bg}; color: {fg}; padding: 0 4px;")
        elif origin == "-":
            bg = colors["diff_del_bg"].name()
            fg = colors["diff_del_fg"].name()
            label.setStyleSheet(f"background-color: {bg}; color: {fg}; padding: 0 4px;")

        _configure_content_label(label, self._word_wrap)
        row_layout.addWidget(label, stretch=1)

        if cb is not None:
            self._line_checkboxes.append((line_idx, cb))
        return row, cb

    def _add_line_selector(self, row_layout: QHBoxLayout) -> QCheckBox | None:
        """Add a line-selection checkbox, or nothing for read-only diffs.

        Read-only diffs (commits, comparisons) cannot stage lines, so a
        checkbox there would suggest an action that does not exist.
        """
        if self._read_only:
            return None
        cb = QCheckBox()
        cb.setFixedWidth(20)
        cb.toggled.connect(self._update_lines_button)
        row_layout.addWidget(cb)
        return cb

    def _make_context_row(
        self, text: str, font: QFont,
        old_ln_str: str = "", new_ln_str: str = "",
    ) -> QWidget:
        """Create a non-selectable context row."""
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(0)

        row_layout.addWidget(self._make_ln_label(old_ln_str, font))
        row_layout.addWidget(self._make_ln_label(new_ln_str, font))

        if not self._read_only:
            # Keep context lines aligned with the line checkboxes.
            spacer = QWidget()
            spacer.setFixedWidth(20)
            row_layout.addWidget(spacer)

        # Strip leading space for highlighting, re-add it for display
        raw = text[1:] if text.startswith(" ") else text
        highlighted = _syntax_hl(raw, self._file_path)
        ctx_fg = get_theme_colors()["diff_context_fg"].name()
        if highlighted:
            label = QLabel(f" {highlighted}")
            label.setFont(font)
            label.setTextFormat(Qt.TextFormat.RichText)
            label.setStyleSheet("padding: 0 4px;")
        else:
            label = QLabel(text)
            label.setFont(font)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setStyleSheet(f"color: {ctx_fg}; padding: 0 4px;")
        _configure_content_label(label, self._word_wrap)
        row_layout.addWidget(label, stretch=1)
        return row

    def _update_lines_button(self):
        """Enable/disable the lines action buttons based on selection."""
        if self._lines_btn is None:
            return
        any_checked = any(cb.isChecked() for _, cb in self._line_checkboxes)
        self._lines_btn.setEnabled(any_checked)
        if self._discard_lines_btn is not None:
            self._discard_lines_btn.setEnabled(any_checked)

    def _on_lines_action(self):
        """Emit signal with selected line indices."""
        selected = {idx for idx, cb in self._line_checkboxes if cb.isChecked()}
        if selected:
            self.lines_action_clicked.emit(self._hunk_index, selected)

    def _on_discard_lines_action(self):
        """Emit signal with selected line indices for discard."""
        selected = {idx for idx, cb in self._line_checkboxes if cb.isChecked()}
        if selected:
            self.discard_lines_clicked.emit(self._hunk_index, selected)

    def _on_hunk_toggled(self, checked: bool):
        """Toggle all line checkboxes and emit hunk_toggled signal."""
        for _, cb in self._line_checkboxes:
            cb.setChecked(checked)
        self.hunk_toggled.emit(self._hunk_index, checked)


# ── Split (Side-by-Side) Hunk Widget ────────────────────────────────

class SplitHunkWidget(_PinnedHeaderMixin, QWidget):
    """Displays a diff hunk in side-by-side (split) view.

    Left column shows old lines, right column shows new lines.
    Only supports hunk-level stage/unstage (no line-level checkboxes).
    """

    action_clicked = Signal(int)
    discard_clicked = Signal(int)

    def __init__(self, hunk: DiffHunkInfo, hunk_index: int, is_staged: bool,
                 parent=None, read_only: bool = False, word_wrap: bool = False):
        super().__init__(parent)
        self._hunk_index = hunk_index
        self._word_wrap = word_wrap

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Header
        colors = get_theme_colors()
        header = QHBoxLayout()
        header.setContentsMargins(4, 2, 4, 2)
        header_label = QLabel(hunk.header.strip())
        hunk_fg = colors["diff_hunk_fg"].name()
        header_label.setStyleSheet(
            f"color: {hunk_fg}; font-family: Menlo, Consolas, 'DejaVu Sans Mono'; font-size: 11px;"
        )
        header.addWidget(header_label)
        header.addStretch()

        if not read_only:
            # "Discard Hunk" button (only for unstaged hunks)
            if not is_staged:
                danger_fg = colors["danger_fg"].name()
                discard_btn = QPushButton("Discard Hunk")
                discard_btn.setFixedHeight(22)
                discard_btn.setStyleSheet(_btn_ss(danger_fg))
                discard_btn.clicked.connect(
                    lambda: self.discard_clicked.emit(self._hunk_index)
                )
                header.addWidget(discard_btn)

            action_text = "Unstage Hunk" if is_staged else "Stage Hunk"
            btn = QPushButton(action_text)
            btn.setFixedHeight(22)
            btn.setStyleSheet(_btn_ss())
            btn.clicked.connect(lambda: self.action_clicked.emit(self._hunk_index))
            header.addWidget(btn)
        self._install_header_bar(header, outer, header_label)

        # Side-by-side content
        split = QHBoxLayout()
        split.setContentsMargins(0, 0, 0, 0)
        split.setSpacing(0)

        left_panel = QVBoxLayout()
        left_panel.setContentsMargins(0, 0, 0, 0)
        left_panel.setSpacing(0)

        # Vertical separator
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.VLine)
        divider.setStyleSheet(f"color: {colors['diff_divider'].name()};")
        divider.setFixedWidth(1)

        right_panel = QVBoxLayout()
        right_panel.setContentsMargins(0, 0, 0, 0)
        right_panel.setSpacing(0)

        font = _mono_font()
        groups = _pair_changed_lines(hunk.lines)

        for group in groups:
            if group[0] == "context":
                for line in group[1]:
                    content = line.content.rstrip("\n")
                    if line.origin in (">", "<"):
                        text = "\\ No newline at end of file"
                    else:
                        text = f" {content}"
                    left_panel.addWidget(self._make_label(text, font, "context"))
                    right_panel.addWidget(self._make_label(text, font, "context"))
            else:
                dels = group[1]
                adds = group[2]
                max_len = max(len(dels), len(adds))
                for j in range(max_len):
                    if j < len(dels) and j < len(adds):
                        del_content = dels[j].content.rstrip("\n")
                        add_content = adds[j].content.rstrip("\n")
                        old_html, new_html = _compute_word_diff(
                            del_content, add_content
                        )
                        left_panel.addWidget(
                            self._make_label(f"-{old_html}", font, "del", rich=True)
                        )
                        right_panel.addWidget(
                            self._make_label(f"+{new_html}", font, "add", rich=True)
                        )
                    elif j < len(dels):
                        content = dels[j].content.rstrip("\n")
                        left_panel.addWidget(
                            self._make_label(
                                f"-{html.escape(content)}", font, "del", rich=True,
                            )
                        )
                        right_panel.addWidget(self._make_label("", font, "blank"))
                    else:
                        content = adds[j].content.rstrip("\n")
                        left_panel.addWidget(self._make_label("", font, "blank"))
                        right_panel.addWidget(
                            self._make_label(
                                f"+{html.escape(content)}", font, "add", rich=True,
                            )
                        )

        left_panel.addStretch()
        right_panel.addStretch()

        left_w = QWidget()
        left_w.setLayout(left_panel)
        right_w = QWidget()
        right_w.setLayout(right_panel)

        split.addWidget(left_w, stretch=1)
        split.addWidget(divider)
        split.addWidget(right_w, stretch=1)
        outer.addLayout(split)

    def _make_label(
        self, text: str, font: QFont, kind: str, rich: bool = False,
    ) -> QLabel:
        """Create a styled label for a split-view line."""
        label = QLabel(text)
        label.setFont(font)
        if rich:
            label.setTextFormat(Qt.TextFormat.RichText)
        else:
            label.setTextFormat(Qt.TextFormat.PlainText)

        colors = get_theme_colors()
        styles = {
            "del": f"background-color: {colors['diff_del_bg'].name()}; color: {colors['diff_del_fg'].name()}; padding: 0 4px;",
            "add": f"background-color: {colors['diff_add_bg'].name()}; color: {colors['diff_add_fg'].name()}; padding: 0 4px;",
            "context": f"color: {colors['diff_context_fg'].name()}; padding: 0 4px;",
            "blank": f"background-color: {colors['diff_blank_bg'].name()}; padding: 0 4px;",
        }
        label.setStyleSheet(styles.get(kind, "padding: 0 4px;"))
        if kind != "blank":
            _configure_content_label(label, self._word_wrap)
        return label


# ── Main Diff Viewer ─────────────────────────────────────────────────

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
    discard_hunk_requested = Signal(int)
    stage_lines_requested = Signal(int, object)
    stage_selected_hunks_requested = Signal(object)  # list[int] of hunk indices
    unstage_selected_hunks_requested = Signal(object)
    discard_selected_hunks_requested = Signal(object)
    unstage_lines_requested = Signal(int, object)
    discard_lines_requested = Signal(int, object)
    external_diff_requested = Signal()
    whitespace_toggled = Signal(bool)
    context_lines_changed = Signal(int)
    word_wrap_toggled = Signal(bool)
    split_mode_changed = Signal(bool)
    open_file_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_diff: DiffFileInfo | None = None
        self._is_staged_view = False
        self._read_only = False
        self._hunk_widgets: list[QWidget] = []
        self._current_hunk_idx: int = -1
        self._split_mode: bool = False
        self._selected_hunks: set[int] = set()
        self._word_wrap: bool = False
        self._placeholder = "Select a file to see its changes"
        self._setup_ui()
        self._show_placeholder()

    def set_read_only(self, read_only: bool):
        """Set read-only mode (hides stage/unstage buttons on hunks)."""
        self._read_only = read_only

    @property
    def is_read_only(self) -> bool:
        return self._read_only

    @property
    def is_staged_view(self) -> bool:
        """Whether the shown diff is of staged (index) changes."""
        return self._is_staged_view

    def set_whitespace_ignore(self, ignore: bool):
        """Set whitespace toggle state without emitting signal."""
        self._ws_toggle.blockSignals(True)
        self._ws_toggle.setChecked(ignore)
        self._ws_toggle.blockSignals(False)

    def set_context_lines(self, lines: int):
        """Set context lines spinner without emitting signal."""
        self._ctx_spinner.blockSignals(True)
        self._ctx_spinner.setValue(lines)
        self._ctx_spinner.blockSignals(False)

    def set_word_wrap(self, wrap: bool):
        """Set word wrap state without emitting signal."""
        self._wrap_btn.blockSignals(True)
        self._wrap_btn.setChecked(wrap)
        self._wrap_btn.blockSignals(False)
        self._word_wrap = wrap
        self._scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff if wrap
            else Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        # Re-display current diff to apply word wrap to all labels
        if self._current_diff:
            self.display_diff(self._current_diff, self._is_staged_view)

    def set_split_mode(self, split: bool):
        """Set unified or side-by-side diff mode without emitting signals."""
        self._split_mode = split
        self._mode_btn.setText("Unified" if self._split_mode else "Split")
        if self._current_diff:
            self.display_diff(self._current_diff, self._is_staged_view)

    def keyPressEvent(self, event):
        """Handle keyboard shortcuts for hunk navigation and actions."""
        key = event.key()
        if key == Qt.Key.Key_N and not event.modifiers():
            self._on_next_hunk()
        elif key == Qt.Key.Key_N and event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self._on_prev_hunk()
        elif key == Qt.Key.Key_S and not event.modifiers():
            self._on_stage_current_hunk()
        elif key == Qt.Key.Key_D and not event.modifiers():
            self._on_discard_current_hunk()
        else:
            super().keyPressEvent(event)

    def _on_stage_current_hunk(self):
        """Stage or unstage the current hunk via keyboard shortcut."""
        if self._current_hunk_idx < 0 or self._read_only:
            return
        if self._current_hunk_idx >= len(self._hunk_widgets):
            return
        if self._is_staged_view:
            self.unstage_hunk_requested.emit(self._current_hunk_idx)
        else:
            self.stage_hunk_requested.emit(self._current_hunk_idx)

    def _on_discard_current_hunk(self):
        """Discard the current hunk via keyboard shortcut (unstaged only)."""
        if self._current_hunk_idx < 0 or self._read_only:
            return
        if self._current_hunk_idx >= len(self._hunk_widgets):
            return
        if not self._is_staged_view:
            self.discard_hunk_requested.emit(self._current_hunk_idx)

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Header with file path and mode toggle
        header = QHBoxLayout()
        self._path_label = QLabel("")
        self._path_label.setStyleSheet("font-weight: bold; padding: 4px;")
        header.addWidget(self._path_label)
        header.addStretch()

        self._external_btn = QPushButton("External Diff")
        self._external_btn.setFixedHeight(22)
        self._external_btn.setStyleSheet(_btn_ss())
        self._external_btn.clicked.connect(self.external_diff_requested)
        self._external_btn.setToolTip(
            "Open in external diff tool (configure on first use)"
        )
        header.addWidget(self._external_btn)

        self._mode_btn = QPushButton("Split")
        self._mode_btn.setFixedHeight(22)
        self._mode_btn.setFixedWidth(60)
        self._mode_btn.setStyleSheet(_btn_ss())
        self._mode_btn.clicked.connect(self._toggle_split_mode)
        header.addWidget(self._mode_btn)
        layout.addLayout(header)

        # Navigation bar
        nav = QHBoxLayout()
        nav.setContentsMargins(4, 0, 4, 0)

        self._hunk_label = QLabel("")
        self._hunk_label.setStyleSheet("font-size: 11px;")
        nav.addWidget(self._hunk_label)
        nav.addStretch()

        self._prev_btn = QPushButton("\u25b2 Prev")
        self._prev_btn.setFixedHeight(22)
        self._prev_btn.setFixedWidth(70)
        self._prev_btn.setStyleSheet(_btn_ss())
        self._prev_btn.clicked.connect(self._on_prev_hunk)
        self._prev_btn.setEnabled(False)
        nav.addWidget(self._prev_btn)

        self._next_btn = QPushButton("\u25bc Next")
        self._next_btn.setFixedHeight(22)
        self._next_btn.setFixedWidth(70)
        self._next_btn.setStyleSheet(_btn_ss())
        self._next_btn.clicked.connect(self._on_next_hunk)
        self._next_btn.setEnabled(False)
        nav.addWidget(self._next_btn)

        # Batch action button for selected hunks
        self._batch_btn = QPushButton("Stage Selected")
        self._batch_btn.setFixedHeight(22)
        self._batch_btn.setStyleSheet(_btn_ss())
        self._batch_btn.clicked.connect(self._on_batch_action)
        self._batch_btn.hide()
        nav.addWidget(self._batch_btn)

        # Batch discard button (unstaged only)
        self._batch_discard_btn = QPushButton("Discard Selected")
        self._batch_discard_btn.setFixedHeight(22)
        danger_color = get_theme_colors()["danger_fg"].name()
        self._batch_discard_btn.setStyleSheet(_btn_ss(danger_color))
        self._batch_discard_btn.clicked.connect(self._on_batch_discard)
        self._batch_discard_btn.hide()
        nav.addWidget(self._batch_discard_btn)

        # Whitespace toggle
        self._ws_toggle = QPushButton("WS")
        self._ws_toggle.setFixedHeight(22)
        self._ws_toggle.setFixedWidth(36)
        self._ws_toggle.setCheckable(True)
        self._ws_toggle.setStyleSheet(_btn_ss())
        self._ws_toggle.setToolTip("Ignore whitespace changes")
        self._ws_toggle.toggled.connect(self.whitespace_toggled)
        nav.addWidget(self._ws_toggle)

        # Context lines spinner
        self._ctx_label = QLabel("Ctx:")
        nav.addWidget(self._ctx_label)
        self._ctx_spinner = QSpinBox()
        self._ctx_spinner.setRange(1, 20)
        self._ctx_spinner.setValue(3)
        self._ctx_spinner.setFixedHeight(22)
        self._ctx_spinner.setFixedWidth(50)
        self._ctx_spinner.setStyleSheet(_btn_ss())
        self._ctx_spinner.setToolTip("Number of context lines")
        self._ctx_spinner.valueChanged.connect(self.context_lines_changed)
        nav.addWidget(self._ctx_spinner)

        # Word wrap toggle
        self._wrap_btn = QPushButton("Wrap")
        self._wrap_btn.setFixedHeight(22)
        self._wrap_btn.setFixedWidth(54)
        self._wrap_btn.setCheckable(True)
        self._wrap_btn.setStyleSheet(_btn_ss())
        self._wrap_btn.setToolTip("Toggle word wrap")
        self._wrap_btn.toggled.connect(self.word_wrap_toggled)
        nav.addWidget(self._wrap_btn)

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
        # Keep hunk header bars (and their buttons) in the visible area.
        self._scroll.horizontalScrollBar().valueChanged.connect(
            lambda _v: self._pin_hunk_headers()
        )
        self._scroll.viewport().installEventFilter(self)

        # Fallback for binary/no-change messages
        self._message_label = QLabel("")
        self._message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._message_label.hide()
        layout.addWidget(self._message_label)

        self._apply_theme_styles()

        # Accept keyboard focus for shortcut keys
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        # Context menu
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context_menu)

    def _apply_theme_styles(self):
        """(Re)apply theme-dependent inline styles to the toolbar widgets.

        Inline stylesheets are computed from the active theme, so they
        must be rebuilt when the theme changes at runtime.
        """
        self._styled_dark = is_dark_theme()
        for btn in (
            self._external_btn, self._mode_btn, self._prev_btn,
            self._next_btn, self._batch_btn, self._ws_toggle,
            self._ctx_spinner, self._wrap_btn,
        ):
            btn.setStyleSheet(_btn_ss())
        danger_color = get_theme_colors()["danger_fg"].name()
        self._batch_discard_btn.setStyleSheet(_btn_ss(danger_color))
        fg = "#cccccc" if self._styled_dark else "#24292e"
        self._ctx_label.setStyleSheet(f"font-size: 11px; color: {fg};")

    def _sync_theme(self):
        """Restyle if the theme changed since the widgets were styled."""
        if is_dark_theme() == getattr(self, "_styled_dark", None):
            return
        self._apply_theme_styles()
        # Hunk widgets bake theme colors in; rebuild them.
        if self._current_diff:
            self.display_diff(self._current_diff, self._is_staged_view)

    def changeEvent(self, event):
        """Restyle when the application theme (palette) changes."""
        super().changeEvent(event)
        if event.type() in (
            QEvent.Type.PaletteChange,
            QEvent.Type.ApplicationPaletteChange,
            QEvent.Type.StyleChange,
        ):
            self._sync_theme()

    def showEvent(self, event):
        """Catch theme changes made while this viewer was hidden."""
        self._sync_theme()
        super().showEvent(event)

    def _toggle_split_mode(self):
        """Toggle between unified and split diff view."""
        self.set_split_mode(not self._split_mode)
        self.split_mode_changed.emit(self._split_mode)

    def display_diff(self, diff: DiffFileInfo, is_staged: bool = False):
        """Display a file diff with per-hunk controls."""
        self._current_diff = diff
        self._is_staged_view = is_staged
        self._selected_hunks.clear()
        self._update_batch_buttons()

        # Update batch button label
        self._batch_btn.setText(
            "Unstage Selected" if is_staged else "Stage Selected"
        )
        # Visibility of both batch buttons is handled by
        # _update_batch_buttons() above: only shown with a selection.

        path = diff.new_path or diff.old_path or "(unknown)"
        self._path_label.setText(path)

        # Clear existing hunk widgets
        self._clear_hunks()

        if diff.is_binary:
            self._show_message("Binary file differs")
            return

        if getattr(diff, "is_too_large", False):
            size = _format_size(diff.size) if diff.size else "This file"
            self._show_message(
                f"{size} is larger than the diff limit, so its changes "
                "aren't shown.\nRaise \"Max diff file size\" in Preferences "
                "to see them."
            )
            return

        if not diff.hunks:
            self._show_message("(No changes)")
            return

        self._message_label.hide()
        self._scroll.show()

        for i, hunk in enumerate(diff.hunks):
            if self._split_mode:
                widget = SplitHunkWidget(hunk, i, is_staged,
                                         read_only=self._read_only,
                                         word_wrap=self._word_wrap)
                if not self._read_only:
                    widget.action_clicked.connect(
                        self.unstage_hunk_requested.emit if is_staged
                        else self.stage_hunk_requested.emit
                    )
                    if not is_staged:
                        widget.discard_clicked.connect(
                            self.discard_hunk_requested.emit
                        )
            else:
                widget = HunkWidget(hunk, i, is_staged,
                                    read_only=self._read_only,
                                    file_path=path,
                                    word_wrap=self._word_wrap)
                if not self._read_only:
                    if is_staged:
                        widget.action_clicked.connect(
                            self.unstage_hunk_requested.emit
                        )
                        widget.lines_action_clicked.connect(
                            self.unstage_lines_requested.emit
                        )
                    else:
                        widget.action_clicked.connect(
                            self.stage_hunk_requested.emit
                        )
                        widget.lines_action_clicked.connect(
                            self.stage_lines_requested.emit
                        )
                        widget.discard_clicked.connect(
                            self.discard_hunk_requested.emit
                        )
                        widget.discard_lines_clicked.connect(
                            self.discard_lines_requested.emit
                        )

            # Connect hunk selection checkbox
            if not self._read_only and hasattr(widget, 'hunk_toggled'):
                widget.hunk_toggled.connect(self._on_hunk_selection_changed)

            # Insert before the stretch
            self._hunk_layout.insertWidget(
                self._hunk_layout.count() - 1, widget
            )
            self._hunk_widgets.append(widget)

        self._current_hunk_idx = 0 if self._hunk_widgets else -1
        self._update_nav_state()
        self._pin_hunk_headers()

    def eventFilter(self, obj, event):
        if obj is self._scroll.viewport() and event.type() in (
            QEvent.Type.Resize, QEvent.Type.LayoutRequest,
        ):
            self._pin_hunk_headers()
        return super().eventFilter(obj, event)

    def _pin_hunk_headers(self):
        """Position each hunk's header bar over the visible horizontal span."""
        widgets = getattr(self, "_hunk_widgets", None)
        if not widgets:
            return
        scroll_x = self._scroll.horizontalScrollBar().value()
        view_w = self._scroll.viewport().width()
        for w in widgets:
            if hasattr(w, "pin_header"):
                w.pin_header(scroll_x - w.x(), view_w)

    def clear(self):
        """Clear the diff display."""
        self._current_diff = None
        self._path_label.setText("")
        self._selected_hunks.clear()
        self._update_batch_buttons()
        self._clear_hunks()
        self._show_placeholder()

    def set_placeholder(self, text: str):
        """Set the hint shown while no diff is displayed."""
        self._placeholder = text
        if self._current_diff is None:
            self._show_placeholder()

    def placeholder_text(self) -> str:
        """The hint shown while no diff is displayed."""
        return self._placeholder

    def _show_placeholder(self):
        """Show the empty-state hint instead of a blank pane."""
        self._show_message(self._placeholder)
        self._message_label.setProperty("placeholder", True)
        self._message_label.setStyleSheet("color: #8b949e; font-style: italic;")

    # ── Batch hunk selection ──────────────────────────────────────────

    def _on_hunk_selection_changed(self, hunk_index: int, checked: bool):
        """Track which hunks are selected for batch operations."""
        if checked:
            self._selected_hunks.add(hunk_index)
        else:
            self._selected_hunks.discard(hunk_index)
        self._update_batch_buttons()

    def _update_batch_buttons(self):
        """Show/hide batch action buttons based on selection."""
        has_selection = len(self._selected_hunks) > 0 and not self._read_only
        self._batch_btn.setVisible(has_selection)
        if not self._is_staged_view:
            self._batch_discard_btn.setVisible(has_selection)
        else:
            self._batch_discard_btn.hide()

    def _on_batch_action(self):
        """Stage or unstage all selected hunks."""
        if not self._selected_hunks:
            return
        indices = sorted(self._selected_hunks, reverse=True)
        if self._is_staged_view:
            self.unstage_selected_hunks_requested.emit(indices)
        else:
            self.stage_selected_hunks_requested.emit(indices)

    def _on_batch_discard(self):
        """Discard all selected hunks."""
        if not self._selected_hunks:
            return
        indices = sorted(self._selected_hunks, reverse=True)
        self.discard_selected_hunks_requested.emit(indices)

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
        self._message_label.setProperty("placeholder", False)
        self._message_label.setStyleSheet("")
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

    # ── Context menu ────────────────────────────────────────────────

    @Slot()
    def _on_context_menu(self, pos):
        """Show context menu for the diff viewer."""
        from PySide6.QtWidgets import QMenu, QApplication

        menu = QMenu(self)

        # Copy selection (if any text selected in a hunk widget)
        copy_action = menu.addAction("Copy Selection")
        copy_action.setShortcut(QKeySequence.StandardKey.Copy)
        copy_action.triggered.connect(self._copy_selection)

        # Copy current hunk
        if self._current_diff and self._hunk_widgets:
            copy_hunk_action = menu.addAction("Copy Hunk")
            hunk_idx = self._current_hunk_idx if self._current_hunk_idx >= 0 else 0
            copy_hunk_action.triggered.connect(
                lambda: self._copy_hunk(hunk_idx)
            )

        menu.addSeparator()

        # Open file in editor
        if self._current_diff:
            file_path = self._current_diff.new_path or self._current_diff.old_path
            if file_path:
                open_action = menu.addAction("Open File in Editor")
                open_action.triggered.connect(
                    lambda: self.open_file_requested.emit(file_path)
                )

        menu.exec(self.mapToGlobal(pos))

    def _copy_selection(self):
        """Copy selected text from the focused diff line label."""
        from PySide6.QtWidgets import QApplication, QLabel

        focused = QApplication.focusWidget()
        if focused is not None:
            if hasattr(focused, "textCursor"):
                cursor = focused.textCursor()
                if cursor.hasSelection():
                    QApplication.clipboard().setText(cursor.selectedText())
                    return
            if isinstance(focused, QLabel):
                text = self._label_selected_text(focused)
                if text:
                    QApplication.clipboard().setText(text)
                    return

        for label in self._hunk_container.findChildren(QLabel):
            text = self._label_selected_text(label)
            if text:
                QApplication.clipboard().setText(text)
                return

    @staticmethod
    def _label_selected_text(label: QLabel) -> str:
        """Return selected plain text from a label, if any."""
        if hasattr(label, "hasSelectedText") and label.hasSelectedText():
            return label.selectedText()
        return ""

    def _copy_hunk(self, hunk_idx: int):
        """Copy the full text content of a hunk to clipboard."""
        from PySide6.QtWidgets import QApplication
        if not self._current_diff or hunk_idx >= len(self._current_diff.hunks):
            return
        hunk = self._current_diff.hunks[hunk_idx]
        lines = []
        for line in hunk.lines:
            prefix = " "
            if line.origin == "+":
                prefix = "+"
            elif line.origin == "-":
                prefix = "-"
            lines.append(f"{prefix}{line.content}")
        QApplication.clipboard().setText("\n".join(lines))

    @property
    def current_diff(self) -> DiffFileInfo | None:
        return self._current_diff

    @property
    def current_file_path(self) -> str | None:
        """Get the file path of the current diff."""
        if self._current_diff is None:
            return None
        return self._current_diff.new_path or self._current_diff.old_path
