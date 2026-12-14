"""Hunk buttons stay reachable when long lines make a hunk wider than the pane."""

import pytest
from PySide6.QtWidgets import QLabel, QPushButton

from gitmgr.core.datatypes import DiffFileInfo, DiffHunkInfo, DiffLineInfo, FileStatus
from gitmgr.views.diff_viewer import DiffViewer

LONG = "x = f(" + ", ".join(f"argument_{i}" for i in range(40)) + ")"
BUTTONS = {"Stage Lines", "Discard Lines", "Discard Hunk", "Stage Hunk"}


def _diff():
    lines = [
        DiffLineInfo(" ", "def f():\n", 1, 1),
        DiffLineInfo("-", "    old = 1\n", 2, -1),
        DiffLineInfo("+", "    " + LONG + "\n", -1, 2),
        DiffLineInfo(" ", "    return x\n", 3, 3),
    ]
    hunks = [DiffHunkInfo("@@ -1,3 +1,3 @@ def f():", 1, 3, 1, 3, lines),
             DiffHunkInfo("@@ -20,3 +20,3 @@ def g():", 20, 3, 20, 3, lines)]
    return DiffFileInfo("app.py", "app.py", FileStatus.MODIFIED, hunks=hunks,
                        additions=2, deletions=2)


def _viewer(qtbot, width, split=False):
    v = DiffViewer()
    qtbot.addWidget(v)
    v._split_mode = split
    v.set_read_only(False)
    v.resize(width, 360)
    v.show()
    qtbot.waitExposed(v)
    v.display_diff(_diff(), is_staged=False)
    qtbot.wait(20)
    return v


def _buttons_in_view(v):
    vp = v._scroll.viewport()
    found = []
    for b in v.findChildren(QPushButton):
        if b.text() in BUTTONS:
            r = b.rect().translated(b.mapTo(vp, b.rect().topLeft()))
            found.append((b.text(), vp.rect().contains(r)))
    return found


@pytest.mark.parametrize("split", [False, True])
@pytest.mark.parametrize("width", [420, 640])
def test_buttons_visible_without_scrolling(qtbot, width, split):
    v = _viewer(qtbot, width, split)
    assert v._scroll.horizontalScrollBar().maximum() > 0  # content is wider
    found = _buttons_in_view(v)
    assert found and all(ok for _t, ok in found), found


def test_buttons_follow_horizontal_scroll(qtbot):
    v = _viewer(qtbot, 640)
    bar = v._scroll.horizontalScrollBar()
    bar.setValue(bar.maximum())
    qtbot.wait(20)
    found = _buttons_in_view(v)
    assert found and all(ok for _t, ok in found), found


def test_buttons_keep_full_labels_in_narrow_pane(qtbot):
    v = _viewer(qtbot, 420)
    for b in v.findChildren(QPushButton):
        if b.text() in BUTTONS:
            assert b.width() >= b.sizeHint().width()


def test_hunk_title_keeps_full_text_in_tooltip(qtbot):
    v = _viewer(qtbot, 420)
    bar = v._hunk_widgets[0]._header_bar
    tips = [lbl.toolTip() for lbl in bar.findChildren(QLabel)]
    assert "@@ -1,3 +1,3 @@ def f():" in tips
