"""Tests for GrepPanel."""

from __future__ import annotations

import pytest

from gitmgr.views.grep_panel import GrepPanel


def test_grep_panel_creation(qtbot):
    """GrepPanel creates without error."""
    panel = GrepPanel()
    qtbot.addWidget(panel)
    assert panel._search_input is not None
    assert panel._results_list is not None


def test_grep_panel_search_signal(qtbot):
    """search_requested signal emits on search."""
    panel = GrepPanel()
    qtbot.addWidget(panel)

    emitted = []
    panel.search_requested.connect(lambda p, c: emitted.append((p, c)))

    panel._search_input.setText("test")
    panel._search_btn.click()

    assert len(emitted) == 1
    assert emitted[0] == ("test", True)


def test_grep_panel_result_click(qtbot):
    """Clicking a result emits result_selected."""
    panel = GrepPanel()
    qtbot.addWidget(panel)

    emitted = []
    panel.result_selected.connect(lambda p, ln: emitted.append((p, ln)))

    # Simulate results
    from gitmgr.core.search_ops import GrepResult
    panel.display_results([GrepResult("foo.py", 42, "hello world")])

    # Click the item
    panel._results_list.item(0).setSelected(True)
    panel._results_list.itemClicked.emit(panel._results_list.item(0))

    assert len(emitted) == 1
    assert emitted[0] == ("foo.py", 42)
