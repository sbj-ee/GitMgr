"""Tests for TP16 diff viewer word wrap and keyboard shortcuts."""

from __future__ import annotations

import pytest

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from gitmgr.core.datatypes import DiffFileInfo, DiffHunkInfo, DiffLineInfo
from gitmgr.views.diff_viewer import DiffViewer, _configure_content_label


def _make_diff() -> DiffFileInfo:
    return DiffFileInfo(
        old_path="test.py",
        new_path="test.py",
        status="modified",
        hunks=[
            DiffHunkInfo(
                header="@@ -1,3 +1,3 @@",
                old_start=1,
                old_lines=3,
                new_start=1,
                new_lines=3,
                lines=[
                    DiffLineInfo(origin=" ", content="ctx", old_lineno=1, new_lineno=1),
                    DiffLineInfo(origin="-", content="old", old_lineno=2, new_lineno=-1),
                    DiffLineInfo(origin="+", content="new", old_lineno=-1, new_lineno=2),
                ],
            )
        ],
        is_binary=False,
        additions=1,
        deletions=1,
    )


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


def test_set_word_wrap_applies_to_diff_labels(qtbot):
    """Word wrap should be enabled on rendered diff line labels."""
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    viewer.set_word_wrap(True)
    viewer.display_diff(_make_diff(), is_staged=False)

    wrapped = [
        label
        for label in viewer._hunk_container.findChildren(QLabel)
        if label.wordWrap()
        and label.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse
    ]
    assert wrapped


def test_set_split_mode(qtbot):
    """set_split_mode updates internal state and button label."""
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    viewer.set_split_mode(True)
    assert viewer._split_mode is True
    assert viewer._mode_btn.text() == "Unified"
    viewer.set_split_mode(False)
    assert viewer._split_mode is False
    assert viewer._mode_btn.text() == "Split"


def test_split_mode_signal(qtbot):
    """Split button emits split_mode_changed with the new mode."""
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    emitted = []
    viewer.split_mode_changed.connect(lambda v: emitted.append(v))
    viewer._mode_btn.click()
    assert emitted == [True]
    viewer._mode_btn.click()
    assert emitted == [True, False]


def test_content_labels_are_selectable(qtbot):
    """Diff line labels should allow text selection for copy."""
    label = QLabel("+added line")
    _configure_content_label(label, word_wrap=False)
    assert label.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse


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
