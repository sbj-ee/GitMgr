"""Tests for batch discard confirmation in WorkingCopyView."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from gitmgr.views.working_copy_view import WorkingCopyView


def test_confirm_batch_discard_emits_on_yes(qtbot):
    """Confirming batch discard emits discard_file_requested for each file."""
    view = WorkingCopyView()
    qtbot.addWidget(view)

    emitted = []
    view.discard_file_requested.connect(lambda p: emitted.append(p))

    paths = ["file1.txt", "file2.txt"]

    # Mock QMessageBox to return Yes
    with patch(
        "gitmgr.views.working_copy_view.QMessageBox.question",
        return_value=WorkingCopyView.__module__  # will be overridden below
    ):
        from PySide6.QtWidgets import QMessageBox
        with patch(
            "gitmgr.views.working_copy_view.QMessageBox.question",
            return_value=QMessageBox.StandardButton.Yes,
        ):
            view._confirm_batch_discard(paths)

    assert len(emitted) == 2
    assert emitted[0] == "file1.txt"
    assert emitted[1] == "file2.txt"


def test_confirm_batch_discard_cancel(qtbot):
    """Cancelling batch discard does not emit signals."""
    view = WorkingCopyView()
    qtbot.addWidget(view)

    emitted = []
    view.discard_file_requested.connect(lambda p: emitted.append(p))

    from PySide6.QtWidgets import QMessageBox
    with patch(
        "gitmgr.views.working_copy_view.QMessageBox.question",
        return_value=QMessageBox.StandardButton.Cancel,
    ):
        view._confirm_batch_discard(["file1.txt", "file2.txt"])

    assert len(emitted) == 0
