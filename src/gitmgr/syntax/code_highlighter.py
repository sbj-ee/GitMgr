"""Language-aware syntax highlighting for diff content lines."""

from __future__ import annotations

from functools import lru_cache

from loguru import logger

try:
    from pygments import highlight as _highlight
    from pygments.formatters import HtmlFormatter
    from pygments.lexers import get_lexer_for_filename, TextLexer
    from pygments.util import ClassNotFound

    HAS_PYGMENTS = True
except ImportError:
    HAS_PYGMENTS = False
    logger.debug("Pygments not available; syntax highlighting disabled")


_FORMATTER_LIGHT = None
_FORMATTER_DARK = None

if HAS_PYGMENTS:
    _FORMATTER_LIGHT = HtmlFormatter(
        nowrap=True, noclasses=True, nobackground=True, style="default",
    )
    _FORMATTER_DARK = HtmlFormatter(
        nowrap=True, noclasses=True, nobackground=True, style="monokai",
    )


@lru_cache(maxsize=256)
def _get_lexer(filename: str):
    """Get a Pygments lexer for the given filename, cached."""
    if not HAS_PYGMENTS:
        return None
    try:
        return get_lexer_for_filename(filename)
    except ClassNotFound:
        return None


def syntax_highlight_line(
    content: str, file_path: str, dark_mode: bool = False,
) -> str | None:
    """Syntax-highlight a single line of code content.

    Args:
        content: The raw text content (without +/- prefix).
        file_path: The file path (used for lexer detection by extension).
        dark_mode: Whether to use dark theme colors.

    Returns:
        HTML string with inline-styled <span> tags, or None if no
        highlighting is available.
    """
    if not HAS_PYGMENTS or not content.strip():
        return None

    lexer = _get_lexer(file_path)
    if lexer is None:
        return None

    formatter = _FORMATTER_DARK if dark_mode else _FORMATTER_LIGHT
    try:
        result = _highlight(content + "\n", lexer, formatter).rstrip("\n")
        return result
    except Exception:
        return None


@lru_cache(maxsize=256)
def _get_block_lexer(filename: str):
    """Lexer for multi-line runs: keeps leading/trailing blank lines so
    the output splits back into exactly one entry per input line."""
    if not HAS_PYGMENTS:
        return None
    try:
        return get_lexer_for_filename(filename, stripnl=False, stripall=False)
    except ClassNotFound:
        return None


def syntax_highlight_lines(
    lines: list[str], file_path: str, dark_mode: bool = False,
) -> list[str] | None:
    """Syntax-highlight a run of consecutive lines in one pass.

    Much faster than one syntax_highlight_line() call per line, and
    multi-line constructs (strings, comments) are colored correctly within
    the run. Pygments' HTML formatter closes and reopens spans at each
    newline, so every returned entry is self-contained HTML.

    Returns one HTML string per input line, or None when highlighting is
    unavailable (caller should fall back to escaped plain text).
    """
    if not HAS_PYGMENTS or not lines or not file_path:
        return None
    lexer = _get_block_lexer(file_path)
    if lexer is None:
        return None
    formatter = _FORMATTER_DARK if dark_mode else _FORMATTER_LIGHT
    try:
        result = _highlight("\n".join(lines) + "\n", lexer, formatter)
    except Exception:
        return None
    out = result.split("\n")
    if out and out[-1] == "":
        out.pop()
    if len(out) != len(lines):
        return None  # Unexpected shape: let the caller fall back
    return out
