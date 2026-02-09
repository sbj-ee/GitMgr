"""Tests for stash selected files UI in WorkingCopyView."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from gitmgr.views.working_copy_view import WorkingCopyView


def test_stash_files_signal_exists(qtbot):
    """WorkingCopyView has a stash_files_requested signal."""
    view = WorkingCopyView()
    qtbot.addWidget(view)
    assert hasattr(view, "stash_files_requested")


def test_stash_files_signal_emits(qtbot):
    """stash_files_requested emits paths and message."""
    view = WorkingCopyView()
    qtbot.addWidget(view)

    emitted = []
    view.stash_files_requested.connect(lambda paths, msg: emitted.append((paths, msg)))

    # Directly emit to test signal type
    view.stash_files_requested.emit(["file1.txt", "file2.txt"], "test message")
    assert len(emitted) == 1
    assert emitted[0][0] == ["file1.txt", "file2.txt"]
    assert emitted[0][1] == "test message"
