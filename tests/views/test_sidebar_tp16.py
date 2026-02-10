"""Tests for TP16 sidebar additions: worktree section, submodule signals, web repo info."""

from __future__ import annotations

import pytest

from gitmgr.views.sidebar import Sidebar


def test_worktree_signals_exist(qtbot):
    """Sidebar should have worktree signals."""
    sidebar = Sidebar()
    qtbot.addWidget(sidebar)
    assert hasattr(sidebar, "worktree_open_requested")
    assert hasattr(sidebar, "worktree_remove_requested")


def test_submodule_extended_signals_exist(qtbot):
    """Sidebar should have deinit and recursive update signals."""
    sidebar = Sidebar()
    qtbot.addWidget(sidebar)
    assert hasattr(sidebar, "submodule_deinit_requested")
    assert hasattr(sidebar, "submodule_recursive_update_requested")


def test_worktrees_section_exists(qtbot):
    """Sidebar should have a WORKTREES section header."""
    sidebar = Sidebar()
    qtbot.addWidget(sidebar)
    assert hasattr(sidebar, "_worktrees_item")
    assert "WORKTREES" in sidebar._worktrees_item.text(0)


def test_web_repo_info_default(qtbot):
    """Web repo info should default to None."""
    sidebar = Sidebar()
    qtbot.addWidget(sidebar)
    assert sidebar._web_repo_info is None


def test_set_web_repo_info(qtbot):
    """set_web_repo_info should store the info."""
    from gitmgr.core.remote_url_parser import WebRepoInfo
    sidebar = Sidebar()
    qtbot.addWidget(sidebar)
    info = WebRepoInfo(host="github.com", owner="user", repo="repo", base_url="https://github.com/user/repo")
    sidebar.set_web_repo_info(info)
    assert sidebar._web_repo_info is info
