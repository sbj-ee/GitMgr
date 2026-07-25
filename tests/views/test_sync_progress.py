"""Tests for status bar progress widget."""

from __future__ import annotations

from gitmgr.views.main_window import MainWindow
from gitmgr.views.statusbar_progress import StatusBarProgress


def test_status_bar_progress_stop(qtbot):
    widget = StatusBarProgress()
    qtbot.addWidget(widget)
    widget.start("Syncing...")
    widget.stop()
    assert widget._message_label.text() == "Done"


def test_sync_complete_handler(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window._progress_widget.start("Syncing...")
    window._progress_widget.on_finished({"phase": "complete"})
    window._on_sync_complete(
        {"phase": "complete", "pull": {"merge": "up_to_date"}, "push": {}}
    )
    assert window._progress_widget._message_label.text() == "Done"
