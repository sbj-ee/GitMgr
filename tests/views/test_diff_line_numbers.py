"""Tests for diff viewer line numbers."""

from __future__ import annotations

import pytest

from gitmgr.core.datatypes import DiffFileInfo, DiffHunkInfo, DiffLineInfo
from gitmgr.views.diff_viewer import HunkWidget, _parse_hunk_line_numbers


def test_parse_hunk_header_line_numbers():
    """Parse old/new line numbers from hunk header."""
    old, new = _parse_hunk_line_numbers("@@ -10,5 +20,7 @@")
    assert old == 10
    assert new == 20


def test_parse_hunk_header_single_line():
    """Parse hunk header with single-line range."""
    old, new = _parse_hunk_line_numbers("@@ -1 +1 @@")
    assert old == 1
    assert new == 1


def test_parse_hunk_header_with_context():
    """Parse hunk header with context text after @@."""
    old, new = _parse_hunk_line_numbers("@@ -5,3 +8,4 @@ def foo():")
    assert old == 5
    assert new == 8


def test_hunk_widget_has_line_numbers(qtbot):
    """HunkWidget should render line number labels."""
    hunk = DiffHunkInfo(
        header="@@ -1,3 +1,3 @@",
        old_start=1, old_lines=3, new_start=1, new_lines=3,
        lines=[
            DiffLineInfo(origin=" ", content="context line", old_lineno=1, new_lineno=1),
            DiffLineInfo(origin="-", content="old line", old_lineno=2, new_lineno=-1),
            DiffLineInfo(origin="+", content="new line", old_lineno=-1, new_lineno=2),
            DiffLineInfo(origin=" ", content="more context", old_lineno=3, new_lineno=3),
        ],
    )
    widget = HunkWidget(hunk, 0, False, read_only=True)
    qtbot.addWidget(widget)

    # Widget should have been created without errors
    assert widget is not None
    # Verify old_start and new_start were parsed
    assert widget._old_start == 1
    assert widget._new_start == 1
