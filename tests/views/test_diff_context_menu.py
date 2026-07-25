"""Tests for TP17 diff viewer context menu."""

from __future__ import annotations

import pytest

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel

from gitmgr.views.diff_viewer import DiffViewer, _configure_content_label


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


def test_copy_selection_uses_label_selected_text(qtbot):
    """Copy selection should read QLabel.selectedText()."""
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    label = QLabel("selected diff text")
    _configure_content_label(label, word_wrap=False)
    label.setSelection(0, len("selected"))
    viewer._hunk_container.layout().addWidget(label)

    viewer._copy_selection()

    assert QApplication.clipboard().text() == "selected"
