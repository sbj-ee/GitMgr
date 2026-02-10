"""Tests for TP16 history view web repo integration."""

from __future__ import annotations

import pytest

from gitmgr.core.remote_url_parser import WebRepoInfo
from gitmgr.views.history_view import HistoryView


def test_web_repo_info_default(qtbot):
    """Default web repo info should be None."""
    view = HistoryView()
    qtbot.addWidget(view)
    assert view._web_repo_info is None


def test_set_web_repo_info(qtbot):
    """set_web_repo_info stores the info."""
    view = HistoryView()
    qtbot.addWidget(view)
    info = WebRepoInfo(
        host="github.com", owner="user", repo="repo",
        base_url="https://github.com/user/repo",
    )
    view.set_web_repo_info(info)
    assert view._web_repo_info is info


def test_set_web_repo_info_none(qtbot):
    """Can set web repo info back to None."""
    view = HistoryView()
    qtbot.addWidget(view)
    info = WebRepoInfo(
        host="github.com", owner="user", repo="repo",
        base_url="https://github.com/user/repo",
    )
    view.set_web_repo_info(info)
    view.set_web_repo_info(None)
    assert view._web_repo_info is None
