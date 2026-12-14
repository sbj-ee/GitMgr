"""Diff viewer rendering: indentation, escaping, and batch-button visibility."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import QLabel

from gitmgr.core.datatypes import (
    DiffFileInfo,
    DiffHunkInfo,
    DiffLineInfo,
    FileStatus,
)
from gitmgr.views.diff_viewer import DiffViewer


def _diff(path: str = "pkg/mod.py") -> DiffFileInfo:
    lines = [
        DiffLineInfo(" ", "def f(x):\n", 1, 1),
        DiffLineInfo(" ", "        if x:\n", 2, 2),
        DiffLineInfo("-", "            return a<b\n", 3, -1),
        DiffLineInfo("+", "            return a <= b  # spaced\n", -1, 3),
        DiffLineInfo("+", "\treturn 1\n", -1, 4),
    ]
    hunk = DiffHunkInfo("@@ -1,3 +1,4 @@", 1, 3, 1, 4, lines)
    return DiffFileInfo(path, path, FileStatus.MODIFIED, hunks=[hunk])


def _rendered_texts(viewer: DiffViewer) -> list[str]:
    """What each content label actually displays (rich text rendered)."""
    out = []
    for label in viewer.findChildren(QLabel):
        if label.textFormat() == Qt.TextFormat.RichText:
            doc = QTextDocument()
            doc.setHtml(label.text())
            out.append(doc.toPlainText())
        else:
            out.append(label.text())
    return out


def _make_viewer(qtbot, split=False, wrap=False, path="pkg/mod.py"):
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    viewer.set_split_mode(split)
    viewer.set_word_wrap(wrap)
    viewer.display_diff(_diff(path))
    return viewer


def test_unified_view_keeps_indentation(qtbot):
    texts = _rendered_texts(_make_viewer(qtbot))
    assert any(t.endswith("        if x:") for t in texts), texts
    assert any(t.startswith("+            return a <= b  # spaced") for t in texts)
    assert any(t.startswith("-            return a<b") for t in texts)


def test_unified_view_keeps_indentation_with_word_wrap(qtbot):
    texts = _rendered_texts(_make_viewer(qtbot, wrap=True))
    assert any(t.endswith("        if x:") for t in texts), texts


def test_unified_view_without_syntax_highlighting(qtbot):
    # Unknown extension: plain-text path must still keep indentation.
    texts = _rendered_texts(_make_viewer(qtbot, path="notes.unknownext"))
    assert any(t.endswith("        if x:") for t in texts), texts


def test_split_view_keeps_indentation_and_unescapes(qtbot):
    texts = _rendered_texts(_make_viewer(qtbot, split=True))
    assert any("            return a<b" in t for t in texts), texts
    assert not any("&lt;" in t or "&amp;" in t for t in texts)
    assert any(t.startswith("+\treturn 1") for t in texts), texts


def test_split_view_single_sided_line_is_unescaped(qtbot):
    lines = [DiffLineInfo("+", "    if a < b && c:\n", -1, 1)]
    hunk = DiffHunkInfo("@@ -0,0 +1,1 @@", 0, 0, 1, 1, lines)
    diff = DiffFileInfo("x.c", "x.c", FileStatus.MODIFIED, hunks=[hunk])
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    viewer.set_split_mode(True)
    viewer.display_diff(diff)
    texts = _rendered_texts(viewer)
    assert "+    if a < b && c:" in texts, texts


def test_discard_selected_hidden_without_selection(qtbot):
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    viewer.show()
    viewer.display_diff(_diff(), is_staged=False)
    assert not viewer._batch_discard_btn.isVisible()
    assert not viewer._batch_btn.isVisible()

    viewer._on_hunk_selection_changed(0, True)
    assert viewer._batch_discard_btn.isVisible()
    assert viewer._batch_btn.isVisible()

    viewer._on_hunk_selection_changed(0, False)
    assert not viewer._batch_discard_btn.isVisible()
