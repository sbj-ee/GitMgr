"""Tests for conflict view batch resolution buttons."""

from __future__ import annotations

import pytest

from gitmgr.views.conflict_view import ConflictView


def test_batch_buttons_exist(qtbot):
    """ConflictView should have batch resolution buttons."""
    view = ConflictView()
    qtbot.addWidget(view)
    assert hasattr(view, "_use_ours_all_btn")
    assert hasattr(view, "_use_theirs_all_btn")


def test_batch_ours_signal(qtbot):
    """Clicking 'Use Ours for All' emits resolve_all_ours_requested."""
    view = ConflictView()
    qtbot.addWidget(view)
    emitted = []
    view.resolve_all_ours_requested.connect(lambda: emitted.append(True))
    view._use_ours_all_btn.click()
    assert len(emitted) == 1


def test_batch_theirs_signal(qtbot):
    """Clicking 'Use Theirs for All' emits resolve_all_theirs_requested."""
    view = ConflictView()
    qtbot.addWidget(view)
    emitted = []
    view.resolve_all_theirs_requested.connect(lambda: emitted.append(True))
    view._use_theirs_all_btn.click()
    assert len(emitted) == 1
