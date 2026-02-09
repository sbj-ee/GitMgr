"""Tests for blame view click-to-navigate feature."""

from __future__ import annotations

import pytest

from gitmgr.views.blame_view import BlameView


def test_blame_view_has_commit_reveal_signal(qtbot):
    """BlameView should have commit_reveal_requested signal."""
    view = BlameView()
    qtbot.addWidget(view)
    assert hasattr(view, "commit_reveal_requested")


def test_blame_double_click_sha_emits_signal(qtbot):
    """Double-clicking SHA column emits commit_reveal_requested with full OID."""
    view = BlameView()
    qtbot.addWidget(view)

    from gitmgr.core.datatypes import BlameLineInfo
    from datetime import datetime

    lines = [
        BlameLineInfo(
            line_number=1,
            content="hello world",
            commit_oid="abcdef1234567890abcdef1234567890abcdef12",
            author_name="Test",
            author_date=datetime(2024, 1, 1),
            orig_path="test.py",
            orig_line_number=1,
        ),
    ]
    view.display_blame("test.py", lines)

    emitted = []
    view.commit_reveal_requested.connect(lambda oid: emitted.append(oid))

    # Simulate double-click on SHA column (col 0, row 0)
    view._on_cell_double_clicked(0, 0)

    assert len(emitted) == 1
    assert emitted[0] == "abcdef1234567890abcdef1234567890abcdef12"
