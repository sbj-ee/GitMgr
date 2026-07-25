"""Tests for conflict resolution wizard UI."""

from __future__ import annotations

from gitmgr.utils.theme import get_theme_colors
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


def test_wizard_shows_ancestor_content(qtbot):
    view = ConflictView()
    qtbot.addWidget(view)
    view.set_conflicts([
        {
            "path": "file.txt",
            "ancestor": b"base",
            "ours": b"ours",
            "theirs": b"theirs",
        },
    ])

    assert view._base_editor.toPlainText() == "base"
    assert view._ours_editor.toPlainText() == "ours"
    assert view._theirs_editor.toPlainText() == "theirs"


def test_wizard_marks_pending_files_with_warning_color(qtbot):
    view = ConflictView()
    qtbot.addWidget(view)
    view.set_conflicts([
        {"path": "a.txt", "ours": b"a", "theirs": b"b"},
    ])
    item = view._file_list.item(0)
    colors = get_theme_colors()
    assert item.foreground().color().name() == colors["warning_fg"].name()


def test_wizard_progress_complete_uses_success_chunk(qtbot):
    view = ConflictView()
    qtbot.addWidget(view)
    view.set_conflicts([
        {"path": "a.txt", "ours": b"a", "theirs": b"b"},
    ])
    view.mark_resolved("a.txt")
    colors = get_theme_colors()
    assert colors["success_fg"].name() in view._progress_bar.styleSheet()
