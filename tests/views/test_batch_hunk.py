"""Tests for batch hunk stage/discard buttons in DiffViewer."""

from __future__ import annotations

import pytest

from gitmgr.core.datatypes import DiffFileInfo, DiffHunkInfo, DiffLineInfo
from gitmgr.views.diff_viewer import DiffViewer


def _make_diff_with_hunks(n_hunks: int) -> DiffFileInfo:
    """Create a DiffFileInfo with N hunks."""
    hunks = []
    for i in range(n_hunks):
        start = i * 10 + 1
        hunks.append(DiffHunkInfo(
            header=f"@@ -{start},3 +{start},3 @@",
            old_start=start, old_lines=3, new_start=start, new_lines=3,
            lines=[
                DiffLineInfo(origin=" ", content="ctx", old_lineno=start, new_lineno=start),
                DiffLineInfo(origin="-", content="old", old_lineno=start + 1, new_lineno=-1),
                DiffLineInfo(origin="+", content="new", old_lineno=-1, new_lineno=start + 1),
            ],
        ))
    return DiffFileInfo(
        old_path="test.py",
        new_path="test.py",
        status="modified",
        hunks=hunks,
        is_binary=False,
        additions=n_hunks,
        deletions=n_hunks,
    )


def test_batch_buttons_hidden_by_default(qtbot):
    """Batch stage/discard buttons should be hidden when no hunks selected."""
    viewer = DiffViewer()
    qtbot.addWidget(viewer)
    diff = _make_diff_with_hunks(3)
    viewer.display_diff(diff, is_staged=False)

    assert not viewer._batch_btn.isVisible()


def test_stage_selected_hunks_signal(qtbot):
    """stage_selected_hunks_requested should be emittable."""
    viewer = DiffViewer()
    qtbot.addWidget(viewer)

    emitted = []
    viewer.stage_selected_hunks_requested.connect(lambda indices: emitted.append(indices))

    # Directly emit to test signal
    viewer.stage_selected_hunks_requested.emit([0, 1])
    assert len(emitted) == 1
    assert emitted[0] == [0, 1]


def test_discard_selected_hunks_signal(qtbot):
    """discard_selected_hunks_requested should be emittable."""
    viewer = DiffViewer()
    qtbot.addWidget(viewer)

    emitted = []
    viewer.discard_selected_hunks_requested.connect(lambda indices: emitted.append(indices))

    viewer.discard_selected_hunks_requested.emit([2])
    assert len(emitted) == 1
