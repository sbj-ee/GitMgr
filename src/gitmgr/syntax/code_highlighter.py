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


def _lexer_key(filename: str) -> str:
    """Cache key for lexer lookup: the file type, not the full path.

    Pygments picks lexers by file-name pattern (``*.py``, ``Makefile``), so
    files sharing an extension share a lexer. Keying by full path made every
    new file pay a ~10 ms lookup plus lexer setup.
    """
    base = filename.replace("\\", "/").rsplit("/", 1)[-1]
    dot = base.rfind(".")
    if dot <= 0 or _is_special_name(base):
        return base  # e.g. Makefile, .bashrc, CMakeLists.txt
    return "x" + base[dot:].lower()


@lru_cache(maxsize=1)
def _special_names() -> tuple[frozenset[str], tuple[str, ...]]:
    """File-name patterns Pygments matches on more than the extension."""
    if not HAS_PYGMENTS:
        return frozenset(), ()
    from pygments.lexers._mapping import LEXERS

    exact, globs = set(), []
    for _mod, _name, _aliases, patterns, _mimes in LEXERS.values():
        for pat in patterns:
            if not any(c in pat for c in "*?["):
                exact.add(pat)
            elif not (pat.startswith("*.") and not any(c in pat[2:] for c in "*?[")):
                globs.append(pat)  # e.g. "*.spec.in", "Dockerfile.*"
    return frozenset(exact), tuple(globs)


@lru_cache(maxsize=1024)
def _is_special_name(base: str) -> bool:
    from fnmatch import fnmatch

    exact, globs = _special_names()
    return base in exact or any(fnmatch(base, g) for g in globs)


def _get_block_lexer(filename: str):
    """Lexer for multi-line runs: keeps leading/trailing blank lines so
    the output splits back into exactly one entry per input line."""
    return _block_lexer_for_key(_lexer_key(filename))


@lru_cache(maxsize=256)
def _block_lexer_for_key(key: str):
    if not HAS_PYGMENTS:
        return None
    try:
        return get_lexer_for_filename(key, stripnl=False, stripall=False)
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
