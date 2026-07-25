"""Tests for TP17 state badge and destructive confirmation unification."""

from __future__ import annotations

import pytest

from gitmgr.views.main_window import MainWindow


def test_repo_state_label_exists(qtbot):
    """MainWindow should have a _repo_state_label."""
    window = MainWindow()
    qtbot.addWidget(window)
    assert hasattr(window, "_repo_state_label")
    assert window._repo_state_label.isHidden()


def test_confirm_destructive_returns_true_when_disabled(qtbot):
    """When confirm_destructive_ops is False, _confirm_destructive returns True."""
    window = MainWindow()
    qtbot.addWidget(window)
    window._settings_mgr.confirm_destructive_ops = False
    try:
        assert window._confirm_destructive("Test message") is True
    finally:
        window._settings_mgr.confirm_destructive_ops = True


def test_configure_auto_fetch_timer_uses_settings(qtbot):
    """Auto-fetch timer should use the saved interval when a repo is open."""
    window = MainWindow()
    qtbot.addWidget(window)
    window._settings_mgr.auto_fetch_interval_seconds = 120
    window._repo_path = "/tmp/example.git"
    try:
        window._configure_auto_fetch_timer()
        assert window._auto_fetch_timer.interval() == 120_000
        assert window._auto_fetch_timer.isActive()
    finally:
        window._auto_fetch_timer.stop()
        window._repo_path = None
        window._settings_mgr.auto_fetch_interval_seconds = 300


def test_configure_auto_fetch_timer_stops_when_disabled(qtbot):
    """Auto-fetch timer should stop when interval is zero."""
    window = MainWindow()
    qtbot.addWidget(window)
    window._repo_path = "/tmp/example.git"
    window._auto_fetch_timer.start()
    window._settings_mgr.auto_fetch_interval_seconds = 0
    try:
        window._configure_auto_fetch_timer()
        assert not window._auto_fetch_timer.isActive()
    finally:
        window._repo_path = None
        window._settings_mgr.auto_fetch_interval_seconds = 300
