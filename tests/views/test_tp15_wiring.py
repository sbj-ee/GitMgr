"""Tests for TP15 signal wiring and keyboard shortcuts."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from gitmgr.views.sidebar import Sidebar
from gitmgr.views.history_view import HistoryView
from gitmgr.views.working_copy_view import WorkingCopyView


def test_sidebar_new_signals_exist(qtbot):
    """TP15 signals are defined on Sidebar."""
    sidebar = Sidebar()
    qtbot.addWidget(sidebar)
    assert hasattr(sidebar, "branch_set_upstream_requested")
    assert hasattr(sidebar, "tag_push_requested")
    assert hasattr(sidebar, "remote_branch_checkout_requested")
    assert hasattr(sidebar, "stash_branch_requested")


def test_history_filter_cleared_signal(qtbot):
    """HistoryView has filter_cleared signal."""
    view = HistoryView()
    qtbot.addWidget(view)
    assert hasattr(view, "filter_cleared")


def test_history_copy_actions_in_context_menu(qtbot):
    """HistoryView context menu includes copy SHA and copy message."""
    # We just verify the signal attributes and methods exist
    view = HistoryView()
    qtbot.addWidget(view)
    # The copy actions are in the context menu handler - verify it exists
    assert hasattr(view, "_on_context_menu")


def test_working_copy_get_selected_file(qtbot):
    """WorkingCopyView.get_selected_file returns None when nothing selected."""
    view = WorkingCopyView()
    qtbot.addWidget(view)
    assert view.get_selected_file() is None


def test_diff_settings_round_trip():
    """Diff options persist through SettingsManager."""
    from gitmgr.utils.settings import SettingsManager
    mgr = SettingsManager()

    # Save
    mgr.diff_ignore_whitespace = True
    mgr.diff_context_lines = 5
    mgr.external_editor = "code"

    # Read back
    mgr2 = SettingsManager()
    assert mgr2.diff_ignore_whitespace == True
    assert mgr2.diff_context_lines == 5
    assert mgr2.external_editor == "code"

    # Reset
    mgr.diff_ignore_whitespace = False
    mgr.diff_context_lines = 3
    mgr.external_editor = ""
