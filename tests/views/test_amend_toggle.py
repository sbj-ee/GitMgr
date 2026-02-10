"""Tests for amend toggle auto-loading HEAD message."""

from __future__ import annotations

import pytest

from gitmgr.views.commit_panel import CommitPanel


def test_amend_toggled_signal_exists(qtbot):
    """CommitPanel should have an amend_toggled signal."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    assert hasattr(panel, "amend_toggled")


def test_amend_toggled_signal_emitted(qtbot):
    """Toggling amend checkbox should emit amend_toggled signal."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    emitted = []
    panel.amend_toggled.connect(lambda v: emitted.append(v))
    panel._amend_check.setChecked(True)
    assert len(emitted) == 1
    assert emitted[0] is True
    panel._amend_check.setChecked(False)
    assert len(emitted) == 2
    assert emitted[1] is False
