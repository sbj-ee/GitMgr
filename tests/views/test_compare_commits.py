"""Tests for compare two commits feature in HistoryView."""

from __future__ import annotations

import pytest

from PySide6.QtWidgets import QAbstractItemView

from gitmgr.views.history_view import HistoryView


def test_extended_selection_mode(qtbot):
    """HistoryView table should use ExtendedSelection mode."""
    view = HistoryView()
    qtbot.addWidget(view)
    assert view._table.selectionMode() == QAbstractItemView.SelectionMode.ExtendedSelection


def test_compare_commits_signal_exists(qtbot):
    """HistoryView should have compare_commits_requested signal."""
    view = HistoryView()
    qtbot.addWidget(view)
    assert hasattr(view, "compare_commits_requested")


def test_compare_commits_signal_emittable(qtbot):
    """compare_commits_requested should be emittable with two OIDs."""
    view = HistoryView()
    qtbot.addWidget(view)

    emitted = []
    view.compare_commits_requested.connect(lambda a, b: emitted.append((a, b)))
    view.compare_commits_requested.emit("abc123", "def456")

    assert len(emitted) == 1
    assert emitted[0] == ("abc123", "def456")
