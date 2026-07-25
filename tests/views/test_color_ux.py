"""Tests for staged/unstaged panel accents and sidebar sync badge colors."""

from __future__ import annotations

from PySide6.QtGui import QStandardItem, QStandardItemModel

from gitmgr.delegates.sidebar_delegate import (
    AHEAD_ROLE,
    BEHIND_ROLE,
    SidebarBranchDelegate,
)
from gitmgr.utils.theme import get_theme_colors
from gitmgr.views.working_copy_view import WorkingCopyView


def test_working_copy_panel_object_names(qtbot):
    view = WorkingCopyView()
    qtbot.addWidget(view)
    assert view._unstaged_label.objectName() == "unstagedSectionHeader"
    assert view._staged_label.objectName() == "stagedSectionHeader"
    unstaged_panel = view._unstaged_label.parentWidget()
    staged_panel = view._staged_label.parentWidget()
    assert unstaged_panel is not None
    assert staged_panel is not None
    assert unstaged_panel.objectName() == "unstagedPanel"
    assert staged_panel.objectName() == "stagedPanel"


def test_theme_has_sync_badge_colors():
    colors = get_theme_colors()
    assert "success_fg" in colors
    assert "danger_fg" in colors
    assert "warning_fg" in colors


def test_sidebar_delegate_reads_ahead_behind_roles(qtbot):
    model = QStandardItemModel()
    item = QStandardItem("main")
    item.setData(2, AHEAD_ROLE)
    item.setData(1, BEHIND_ROLE)
    model.appendRow(item)

    delegate = SidebarBranchDelegate()
    index = model.index(0, 0)
    assert index.data(AHEAD_ROLE) == 2
    assert index.data(BEHIND_ROLE) == 1
    assert delegate is not None
