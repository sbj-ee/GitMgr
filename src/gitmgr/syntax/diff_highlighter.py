"""Syntax highlighter for diff output in QTextEdit/QPlainTextEdit."""

from PySide6.QtGui import QFont, QSyntaxHighlighter, QTextCharFormat

from gitmgr.utils.theme import get_theme_colors


class DiffHighlighter(QSyntaxHighlighter):
    """Highlights diff output with colors for additions, deletions, and headers."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rebuild_formats()

    def _rebuild_formats(self):
        """Build text formats from the current theme colors."""
        colors = get_theme_colors()

        # Addition lines (green)
        self._added_fmt = QTextCharFormat()
        self._added_fmt.setForeground(colors["hl_add_fg"])
        self._added_fmt.setBackground(colors["hl_add_bg"])

        # Deletion lines (red)
        self._removed_fmt = QTextCharFormat()
        self._removed_fmt.setForeground(colors["hl_del_fg"])
        self._removed_fmt.setBackground(colors["hl_del_bg"])

        # Hunk headers (blue)
        self._hunk_fmt = QTextCharFormat()
        self._hunk_fmt.setForeground(colors["hl_hunk_fg"])
        self._hunk_fmt.setFontWeight(QFont.Weight.Bold)

        # File headers (bold)
        self._header_fmt = QTextCharFormat()
        self._header_fmt.setFontWeight(QFont.Weight.Bold)

    def refresh_theme(self):
        """Rebuild formats after a theme change and re-highlight."""
        self._rebuild_formats()
        self.rehighlight()

    def highlightBlock(self, text: str):
        """Apply highlighting to a single line of text."""
        if not text:
            return

        if text.startswith("+") and not text.startswith("+++"):
            self.setFormat(0, len(text), self._added_fmt)
        elif text.startswith("-") and not text.startswith("---"):
            self.setFormat(0, len(text), self._removed_fmt)
        elif text.startswith("@@"):
            self.setFormat(0, len(text), self._hunk_fmt)
        elif text.startswith("diff ") or text.startswith("---") or text.startswith("+++"):
            self.setFormat(0, len(text), self._header_fmt)
