"""Tests for copy branch/tag name in sidebar."""

from __future__ import annotations

import pytest

from gitmgr.core.datatypes import BranchInfo, TagInfo
from gitmgr.views.sidebar import Sidebar


def test_sidebar_has_branch_set_upstream_signal(qtbot):
    """Sidebar should have branch_set_upstream_requested signal."""
    sidebar = Sidebar()
    qtbot.addWidget(sidebar)
    assert hasattr(sidebar, "branch_set_upstream_requested")


def test_sidebar_branch_filter_toggle(qtbot):
    """Branch filter should toggle visibility."""
    sidebar = Sidebar()
    qtbot.addWidget(sidebar)
    sidebar.show()

    # Initially hidden (hide() was called in _setup_ui)
    assert sidebar._branch_filter.isHidden()

    # Toggle shows it
    sidebar.toggle_branch_filter()
    assert not sidebar._branch_filter.isHidden()

    # Toggle again hides it
    sidebar.toggle_branch_filter()
    assert sidebar._branch_filter.isHidden()
