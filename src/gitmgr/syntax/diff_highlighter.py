"""Syntax highlighter for diff output in QTextEdit/QPlainTextEdit."""

from PySide6.QtCore import QRegularExpression
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat


class DiffHighlighter(QSyntaxHighlighter):
    """Highlights diff output with colors for additions, deletions, and headers."""

    def __init__(self, parent=None):
        super().__init__(parent)

        # Addition lines (green)
        self._added_fmt = QTextCharFormat()
        self._added_fmt.setForeground(QColor("#22863a"))
        self._added_fmt.setBackground(QColor("#f0fff4"))

        # Deletion lines (red)
        self._removed_fmt = QTextCharFormat()
        self._removed_fmt.setForeground(QColor("#cb2431"))
        self._removed_fmt.setBackground(QColor("#ffeef0"))

        # Hunk headers (blue)
        self._hunk_fmt = QTextCharFormat()
        self._hunk_fmt.setForeground(QColor("#0366d6"))
        self._hunk_fmt.setFontWeight(QFont.Weight.Bold)

        # File headers (bold)
        self._header_fmt = QTextCharFormat()
        self._header_fmt.setFontWeight(QFont.Weight.Bold)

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
