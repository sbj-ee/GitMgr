"""Tests for TP16 diff viewer word wrap and keyboard shortcuts."""

from __future__ import annotations

import pytest

from PySide6.QtCore import Qt

from gitmgr.views.diff_viewer import DiffViewer


def test_word_wrap_toggle_exists(qtbot):
    """DiffViewer should have a word wrap toggle button."""
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    assert hasattr(viewer, "_wrap_btn")
    assert viewer._wrap_btn.isCheckable()


def test_word_wrap_signal(qtbot):
    """Wrap button emits word_wrap_toggled signal."""
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    emitted = []
    viewer.word_wrap_toggled.connect(lambda v: emitted.append(v))
    viewer._wrap_btn.setChecked(True)
    assert len(emitted) == 1
    assert emitted[0] is True


def test_set_word_wrap(qtbot):
    """set_word_wrap updates the button state."""
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    viewer.set_word_wrap(True)
    assert viewer._wrap_btn.isChecked()
    assert viewer._word_wrap is True
    viewer.set_word_wrap(False)
    assert not viewer._wrap_btn.isChecked()
    assert viewer._word_wrap is False


def test_keyboard_shortcut_signals_exist(qtbot):
    """DiffViewer should have hunk stage and discard signals."""
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    assert hasattr(viewer, "stage_hunk_requested")
    assert hasattr(viewer, "discard_hunk_requested")


def test_current_hunk_index_default(qtbot):
    """Default current hunk index should be -1 (no hunks loaded)."""
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    assert viewer._current_hunk_idx == -1
