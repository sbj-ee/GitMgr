"""Tests for TP17 diff viewer context menu."""

from __future__ import annotations

import pytest

from PySide6.QtCore import Qt

from gitmgr.views.diff_viewer import DiffViewer


def test_diff_viewer_has_context_menu_policy(qtbot):
    """DiffViewer should use custom context menu policy."""
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    assert viewer.contextMenuPolicy() == Qt.ContextMenuPolicy.CustomContextMenu


def test_diff_viewer_open_file_signal_exists(qtbot):
    """DiffViewer should have open_file_requested signal."""
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    assert hasattr(viewer, "open_file_requested")
