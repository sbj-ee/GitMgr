"""Tests for TP17 working copy empty state overlay."""

from __future__ import annotations

import pytest

from gitmgr.views.working_copy_view import WorkingCopyView


def test_empty_overlay_exists(qtbot):
    """WorkingCopyView should have an empty state label."""
    view = WorkingCopyView()
    qtbot.addWidget(view)
    assert hasattr(view, "_empty_label")
    assert hasattr(view, "_content_stack")


def test_empty_overlay_shown_when_no_changes(qtbot):
    """Empty overlay should be visible when both lists are empty."""
    view = WorkingCopyView()
    qtbot.addWidget(view)
    view.refresh(unstaged=[], staged=[])
    assert view._content_stack.currentIndex() == 1  # empty page


def test_empty_overlay_hidden_when_changes_exist(qtbot):
    """Empty overlay should be hidden when there are changes."""
    from gitmgr.core.datatypes import FileEntry
    view = WorkingCopyView()
    qtbot.addWidget(view)
    entry = FileEntry(path="test.py", status="modified")
    view.refresh(unstaged=[entry], staged=[])
    assert view._content_stack.currentIndex() == 0  # content page
