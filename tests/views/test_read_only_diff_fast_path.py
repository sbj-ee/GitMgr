"""Read-only (commit history) diffs render as columns, not a widget per line."""

from PySide6.QtWidgets import QCheckBox, QLabel

import re

from gitmgr.core.datatypes import DiffFileInfo, DiffHunkInfo, DiffLineInfo, FileStatus
from gitmgr.syntax.code_highlighter import syntax_highlight_lines
from gitmgr.views.diff_viewer import DiffViewer, HunkWidget


def _line(origin, content):
    return DiffLineInfo(origin=origin, content=content + "\n",
                        old_lineno=-1, new_lineno=-1)


def _hunk(n_ctx=300):
    lines = [_line(" ", f"x_{i} = {i}") for i in range(n_ctx)]
    lines += [_line("-", "old = 1"), _line("+", "new = 2"), _line("+", "extra = 3")]
    lines += [_line(" ", "tail = 0")]
    return DiffHunkInfo(header="@@ -1,302 +1,303 @@", old_start=1, old_lines=302,
                        new_start=1, new_lines=303, lines=lines)


def test_block_highlighter_returns_one_entry_per_line():
    lines = ["", "def f():", '    """doc', '    more"""', "", "    return 1", ""]
    out = syntax_highlight_lines(lines, "x.py")
    assert out is not None and len(out) == len(lines)
    assert syntax_highlight_lines(["a"], "no_lexer.unknownext") is None


def test_read_only_hunk_uses_few_widgets(qtbot):
    w = HunkWidget(_hunk(), 0, False, read_only=True, file_path="a.py")
    qtbot.addWidget(w)
    labels = w.findChildren(QLabel)
    assert len(labels) < 10  # header + 3 columns, not ~5 per line
    assert not w.findChildren(QCheckBox)
    code = w._code_label.text()
    assert code.count("<div style='") == 304 + 1  # rows + wrapper
    plain = re.sub(r"<[^>]+>", "", code)
    assert "old" in plain and "extra = 3" in plain and "x_299 = 299" in plain


def test_read_only_columns_stay_aligned(qtbot):
    w = HunkWidget(_hunk(5), 0, False, read_only=True, file_path="a.py")
    qtbot.addWidget(w)
    cols = [lbl.text() for lbl in w.findChildren(QLabel) if "white-space:pre" in lbl.text()]
    assert len(cols) == 3
    counts = {c.count("<div style='") for c in cols}
    assert counts == {10}  # 5 ctx + 1 del + 2 add + 1 ctx, plus wrapper
    def nums(col):
        return re.findall(r"'>([^<]*)</div>", col)
    old, new = nums(cols[0]), nums(cols[1])
    assert old == ["1", "2", "3", "4", "5", "6", "&nbsp;", "&nbsp;", "7"]
    assert new == ["1", "2", "3", "4", "5", "&nbsp;", "6", "7", "8"]


def test_editable_hunk_keeps_per_line_rows(qtbot):
    w = HunkWidget(_hunk(5), 0, False, read_only=False, file_path="a.py")
    qtbot.addWidget(w)
    assert len(w.findChildren(QCheckBox)) >= 3


def test_commit_view_diff_shows_text(qtbot):
    v = DiffViewer()
    qtbot.addWidget(v)
    v.set_read_only(True)
    d = DiffFileInfo(old_path="a.py", new_path="a.py", status=FileStatus.MODIFIED,
                     hunks=[_hunk(3)], is_binary=False, additions=2, deletions=1)
    v.display_diff(d)
    texts = " ".join(lbl.text() for lbl in v.findChildren(QLabel))
    assert "new" in texts and "x_2" in texts


def test_lexer_cache_key_is_file_type():
    from gitmgr.syntax.code_highlighter import _get_block_lexer, _lexer_key

    assert _lexer_key("a/b/c.py") == _lexer_key("z.py")
    assert _lexer_key("Makefile") == "Makefile"
    assert _lexer_key("tools/CMakeLists.txt") == "CMakeLists.txt"
    assert _get_block_lexer("tools/CMakeLists.txt").name == "CMake"
    assert _get_block_lexer("notes.txt").name != "CMake"


def test_too_large_file_shows_limit_message(qtbot):
    v = DiffViewer()
    qtbot.addWidget(v)
    d = DiffFileInfo(old_path="big.csv", new_path="big.csv",
                     status=FileStatus.MODIFIED, is_too_large=True, size=45541391)
    v.display_diff(d)
    text = v._message_label.text()
    assert "43.4 MB" in text and "Max diff file size" in text
