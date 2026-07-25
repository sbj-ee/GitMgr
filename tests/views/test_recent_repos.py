"""Tests for recent repository settings handling."""

from __future__ import annotations

from gitmgr.utils.settings import SettingsManager
from gitmgr.views.main_window import MainWindow


def test_settings_manager_normalizes_string_recent_repos(qtbot):
    mgr = SettingsManager()
    mgr._settings.setValue("recent_repos", "/tmp/not-a-list")
    assert mgr.recent_repos == []


def test_add_recent_repo_uses_settings_manager(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window._settings_mgr.recent_repos = []
    window._add_recent_repo("/tmp/a")
    window._add_recent_repo("/tmp/b")
    assert window._settings_mgr.recent_repos == ["/tmp/b", "/tmp/a"]
