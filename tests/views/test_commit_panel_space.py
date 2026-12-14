"""The commit panel gets the room it needs without crushing the file lists."""

from PySide6.QtWidgets import QSplitter

from gitmgr.core.datatypes import FileEntry, FileStatus
from gitmgr.views.commit_panel import CommitPanel
from gitmgr.views.working_copy_view import WorkingCopyView


def _entries(n, prefix="f"):
    return [FileEntry(path=f"{prefix}{i}.py", status=FileStatus.MODIFIED) for i in range(n)]


def _view(qtbot, height=650):
    view = WorkingCopyView()
    panel = CommitPanel()
    view.attach_commit_panel(panel)
    qtbot.addWidget(view)
    view.resize(700, height)
    view.show()
    qtbot.waitExposed(view)
    return view, panel


def test_panel_sits_below_a_draggable_divider(qtbot):
    view, panel = _view(qtbot)
    splitter = view._panel_splitter
    assert isinstance(splitter, QSplitter)
    assert splitter.widget(1) is panel
    lists_h, panel_h = splitter.sizes()
    assert panel_h >= panel.minimumSizeHint().height()  # nothing crushed
    assert lists_h > panel_h  # the file lists keep most of the page


def test_message_box_keeps_about_three_lines(qtbot):
    _view_, panel = _view(qtbot, height=520)
    line = panel._message_edit.fontMetrics().lineSpacing()
    assert panel._message_edit.height() >= line * 3


def test_extra_window_height_goes_to_the_file_lists(qtbot):
    view, panel = _view(qtbot, height=600)
    panel_before = view._panel_splitter.sizes()[1]
    view.resize(700, 900)
    qtbot.wait(20)
    lists_after, panel_after = view._panel_splitter.sizes()
    assert panel_after == panel_before
    assert lists_after > 400


def test_filters_appear_only_for_long_lists(qtbot):
    view, _panel = _view(qtbot)
    view.refresh(_entries(3), _entries(2, "s"))
    assert not view._unstaged_filter.isVisible()
    assert not view._staged_filter.isVisible()
    view.refresh(_entries(WorkingCopyView.FILTER_MIN_FILES + 1), _entries(2, "s"))
    assert view._unstaged_filter.isVisible()
    assert not view._staged_filter.isVisible()


def test_active_filter_stays_visible_when_list_shrinks(qtbot):
    view, _panel = _view(qtbot)
    view.refresh(_entries(20), [])
    view._unstaged_filter.setText("f1")
    view.refresh(_entries(3), [])
    assert view._unstaged_filter.isVisible()


def test_pickers_share_one_row_and_hide_when_empty(qtbot):
    panel = CommitPanel()
    qtbot.addWidget(panel)
    panel.show()
    panel._history_combo.clear()
    panel._template_combo.clear()
    panel._update_picker_row()
    assert not panel._picker_row.isVisible()
    panel._history_combo.addItem("Fix bug")
    panel._update_picker_row()
    assert panel._picker_row.isVisible()
    assert panel._history_combo.parentWidget() is panel._template_combo.parentWidget()
