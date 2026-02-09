"""Tests for commit subject character counter."""

from __future__ import annotations

import pytest

from gitmgr.views.commit_panel import CommitPanel


def test_counter_shows_character_count(qtbot):
    """Verify the counter displays the correct character count."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    panel._message_edit.setPlainText("Hello world")
    assert "11/50" in panel._char_counter.text()


def test_counter_color_green_under_50(qtbot):
    """Counter should be green when subject is <= 50 chars."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    panel._message_edit.setPlainText("Short message")
    assert "#28a745" in panel._char_counter.styleSheet()


def test_counter_color_yellow_51_to_72(qtbot):
    """Counter should be yellow when subject is 51-72 chars."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    panel._message_edit.setPlainText("x" * 55)
    assert "#e8a230" in panel._char_counter.styleSheet()


def test_counter_color_red_over_72(qtbot):
    """Counter should be red when subject exceeds 72 chars."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    panel._message_edit.setPlainText("x" * 80)
    assert "#d73a49" in panel._char_counter.styleSheet()


def test_counter_only_counts_first_line(qtbot):
    """Counter should only reflect the first line length."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    panel._message_edit.setPlainText(
        "Short\n\nThis is a much longer body that should not affect the counter"
    )
    assert "5/50" in panel._char_counter.text()


def test_counter_starts_at_zero(qtbot):
    """Counter should show 0/50 initially."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    assert "0/50" in panel._char_counter.text()


def test_counter_boundary_50(qtbot):
    """Counter at exactly 50 should be green."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    panel._message_edit.setPlainText("x" * 50)
    assert "50/50" in panel._char_counter.text()
    assert "#28a745" in panel._char_counter.styleSheet()


def test_counter_boundary_72(qtbot):
    """Counter at exactly 72 should be yellow."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    panel._message_edit.setPlainText("x" * 72)
    assert "72/50" in panel._char_counter.text()
    assert "#e8a230" in panel._char_counter.styleSheet()
