"""Welcome headline, commit panel selection, and empty-state hints."""

from __future__ import annotations

import datetime as dt

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from gitmgr.constants import APP_NAME, split_version
from gitmgr.core.datatypes import (
    CommitInfo,
    DiffFileInfo,
    DiffHunkInfo,
    DiffLineInfo,
    FileStatus,
)


def _commit(oid: str, summary: str = "Change") -> CommitInfo:
    when = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
    return CommitInfo(
        oid=oid, short_oid=oid[:7], message=summary, summary=summary,
        author_name="Ada", author_email="ada@example.com", author_date=when,
        committer_name="Ada", committer_email="ada@example.com",
        committer_date=when,
    )


def _file_diff(path: str) -> DiffFileInfo:
    lines = [DiffLineInfo("+", f"line in {path}\n", -1, 1)]
    hunk = DiffHunkInfo("@@ -0,0 +1,1 @@", 0, 0, 1, 1, lines)
    return DiffFileInfo(path, path, FileStatus.MODIFIED, hunks=[hunk], additions=1)


# ── Version / welcome headline ───────────────────────────────────────


@pytest.mark.parametrize(
    ("raw", "release", "build"),
    [
        ("2.1.0", "2.1.0", ""),
        ("2.1.0-10-g5d24f03", "2.1.0", "10 commits after 2.1.0, 5d24f03"),
        ("2.1.0-1-gabc1234", "2.1.0", "1 commit after 2.1.0, abc1234"),
        ("2.1.0-rc1-3-gabc1234", "2.1.0-rc1", "3 commits after 2.1.0-rc1, abc1234"),
        ("5d24f03", "5d24f03", ""),
    ],
)
def test_split_version(raw, release, build):
    assert split_version(raw) == (release, build)


def test_welcome_title_is_product_name_only(qtbot):
    from gitmgr.views.welcome_view import WelcomeView

    view = WelcomeView()
    qtbot.addWidget(view)
    texts = [lbl.text() for lbl in view.findChildren(QLabel)]
    assert APP_NAME in texts
    assert not any("-g" in t and APP_NAME in t for t in texts)
    assert view._version_label.text().startswith("Version ")


def test_welcome_page_hides_right_panel(qtbot):
    from gitmgr.views.main_window import MainWindow

    window = MainWindow()
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    assert window._center_stack.currentWidget() is window._welcome_view
    assert window._right_stack.isHidden()


# ── History selection → commit panel ─────────────────────────────────


def test_keyboard_selection_emits_commit_selected(qtbot):
    from gitmgr.views.history_view import HistoryView

    view = HistoryView()
    qtbot.addWidget(view)
    view.set_commits([_commit("a" * 40, "first"), _commit("b" * 40, "second")])
    view.show()
    qtbot.waitExposed(view)

    seen = []
    view.commit_selected.connect(lambda c: seen.append(c.oid))
    view._table.selectRow(0)
    view._table.setFocus()
    qtbot.keyClick(view._table, Qt.Key.Key_Down)
    assert seen[-1] == "b" * 40


def test_multi_selection_does_not_emit(qtbot):
    from gitmgr.views.history_view import HistoryView

    view = HistoryView()
    qtbot.addWidget(view)
    view.set_commits([_commit("a" * 40), _commit("b" * 40)])
    seen = []
    view.commit_selected.connect(lambda c: seen.append(c.oid))
    view._table.selectAll()
    assert len(view._table.selectionModel().selectedRows()) == 2
    assert seen == []


def test_commit_detail_shows_first_file_diff(qtbot):
    from gitmgr.views.commit_detail import CommitDetailView

    view = CommitDetailView()
    qtbot.addWidget(view)
    view.display_commit(
        _commit("c" * 40), file_diffs=[_file_diff("a.py"), _file_diff("b.py")]
    )
    assert view.current_oid == "c" * 40
    assert view._diff_viewer._current_diff.new_path == "a.py"
    assert view._file_list.currentIndex().row() == 0


def test_commit_detail_arrow_key_changes_file(qtbot):
    from gitmgr.views.commit_detail import CommitDetailView

    view = CommitDetailView()
    qtbot.addWidget(view)
    view.show()
    qtbot.waitExposed(view)
    view.display_commit(
        _commit("c" * 40), file_diffs=[_file_diff("a.py"), _file_diff("b.py")]
    )
    view._file_list.setFocus()
    qtbot.keyClick(view._file_list, Qt.Key.Key_Down)
    assert view._diff_viewer._current_diff.new_path == "b.py"


def test_main_window_skips_reloading_same_commit(qtbot, monkeypatch):
    from gitmgr.views.main_window import MainWindow

    window = MainWindow()
    qtbot.addWidget(window)
    calls = []
    monkeypatch.setattr(
        window._commit_detail, "display_commit",
        lambda commit, file_diffs=None: (
            calls.append(commit.oid),
            setattr(window._commit_detail, "_current_oid", commit.oid),
        ),
    )
    commit = _commit("d" * 40)
    window._on_commit_selected(commit)
    window._on_commit_selected(commit)  # e.g. click after selection change
    assert calls == ["d" * 40]
    window._on_commit_selected(_commit("e" * 40))
    assert calls == ["d" * 40, "e" * 40]


# ── Empty-state hints ────────────────────────────────────────────────


def test_diff_viewer_shows_placeholder_when_empty(qtbot):
    from gitmgr.views.diff_viewer import DiffViewer

    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    viewer.show()
    qtbot.waitExposed(viewer)
    assert viewer._message_label.isVisible()
    assert viewer._message_label.text() == viewer.placeholder_text()

    viewer.display_diff(_file_diff("x.py"))
    assert not viewer._message_label.isVisible()

    viewer.clear()
    assert viewer._message_label.isVisible()
    assert viewer._message_label.text() == viewer.placeholder_text()


def test_placeholder_text_matches_page(qtbot):
    from gitmgr.views.main_window import MainWindow

    window = MainWindow()
    qtbot.addWidget(window)
    window._apply_layout_for_center_page(
        window._center_stack.indexOf(window._history_view)
    )
    assert "commit" in window._diff_viewer.placeholder_text()
    window._apply_layout_for_center_page(
        window._center_stack.indexOf(window._working_copy)
    )
    assert "file" in window._diff_viewer.placeholder_text()


def test_right_width_not_saved_before_window_is_shown(qtbot):
    from gitmgr.views.main_window import MainWindow

    window = MainWindow()
    qtbot.addWidget(window)
    # Startup hides the panel for the welcome page before show(); the
    # placeholder pre-show width must not become the remembered width.
    assert window._saved_right_width is None


# ── Read-only diffs ──────────────────────────────────────────────────


def _mixed_diff() -> DiffFileInfo:
    lines = [
        DiffLineInfo(" ", "ctx\n", 1, 1),
        DiffLineInfo("-", "old\n", 2, -1),
        DiffLineInfo("+", "new\n", -1, 2),
        DiffLineInfo("+", "extra\n", -1, 3),
    ]
    hunk = DiffHunkInfo("@@ -1,2 +1,3 @@", 1, 2, 1, 3, lines)
    return DiffFileInfo("f.py", "f.py", FileStatus.MODIFIED, hunks=[hunk])


def test_read_only_diff_has_no_checkboxes(qtbot):
    from PySide6.QtWidgets import QCheckBox

    from gitmgr.views.diff_viewer import DiffViewer

    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    viewer.set_read_only(True)
    viewer.display_diff(_mixed_diff())
    assert viewer._hunk_container.findChildren(QCheckBox) == []


def test_editable_diff_keeps_checkboxes(qtbot):
    from PySide6.QtWidgets import QCheckBox

    from gitmgr.views.diff_viewer import DiffViewer

    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    viewer.display_diff(_mixed_diff())
    # 3 changed lines + 1 hunk selector
    assert len(viewer._hunk_container.findChildren(QCheckBox)) == 4


def test_commit_detail_diff_has_no_checkboxes(qtbot):
    from PySide6.QtWidgets import QCheckBox

    from gitmgr.views.commit_detail import CommitDetailView

    view = CommitDetailView()
    qtbot.addWidget(view)
    view.display_commit(_commit("f" * 40), file_diffs=[_mixed_diff()])
    assert view._diff_viewer._hunk_container.findChildren(QCheckBox) == []


def test_working_copy_diff_editable_after_commit_compare(qtbot):
    from gitmgr.views.main_window import MainWindow

    window = MainWindow()
    qtbot.addWidget(window)
    window._diff_viewer.set_read_only(True)  # as _on_compare_commits does
    window._on_diff_loaded({"diff": _mixed_diff(), "is_staged": False})
    assert window._diff_viewer._read_only is False
