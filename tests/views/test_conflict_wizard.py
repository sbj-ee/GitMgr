"""Tests for conflict resolution wizard UI."""

from __future__ import annotations

from gitmgr.views.conflict_view import ConflictView


def test_wizard_progress_updates(qtbot):
    view = ConflictView()
    qtbot.addWidget(view)
    view.set_conflicts([
        {"path": "a.txt", "ours": b"ours", "theirs": b"theirs"},
        {"path": "b.txt", "ours": b"ours", "theirs": b"theirs"},
    ])

    assert view.remaining_conflicts == 2
    assert view.total_conflicts == 2
    assert view._progress_bar.value() == 0

    view.mark_resolved("a.txt")
    assert view.remaining_conflicts == 1
    assert view._progress_bar.value() == 50


def test_wizard_navigation_buttons(qtbot):
    view = ConflictView()
    qtbot.addWidget(view)
    view.set_conflicts([
        {"path": "a.txt", "ours": b"a", "theirs": b"a"},
        {"path": "b.txt", "ours": b"b", "theirs": b"b"},
    ])

    assert view._file_list.currentRow() == 0
    view._next_btn.click()
    assert view._file_list.currentRow() == 1
    view._prev_btn.click()
    assert view._file_list.currentRow() == 0
