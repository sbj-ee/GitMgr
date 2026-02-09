"""Tests for diff viewer toolbar enhancements (WS toggle, context spinner)."""

from __future__ import annotations

import pytest

from gitmgr.views.diff_viewer import DiffViewer


def test_ws_toggle_exists(qtbot):
    """DiffViewer should have a whitespace toggle button."""
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    assert hasattr(viewer, "_ws_toggle")
    assert viewer._ws_toggle.isCheckable()


def test_ctx_spinner_exists(qtbot):
    """DiffViewer should have a context lines spinner."""
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    assert hasattr(viewer, "_ctx_spinner")
    assert viewer._ctx_spinner.value() == 3
    assert viewer._ctx_spinner.minimum() == 1
    assert viewer._ctx_spinner.maximum() == 20


def test_ws_toggle_signal(qtbot):
    """WS toggle emits whitespace_toggled signal."""
    viewer = DiffViewer()
    qtbot.addWidget(viewer)

    emitted = []
    viewer.whitespace_toggled.connect(lambda v: emitted.append(v))

    viewer._ws_toggle.setChecked(True)
    assert len(emitted) == 1
    assert emitted[0] is True

    viewer._ws_toggle.setChecked(False)
    assert len(emitted) == 2
    assert emitted[1] is False
