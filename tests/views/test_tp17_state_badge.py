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
