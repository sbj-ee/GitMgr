"""Tests for commit subject character counter.

The subject limit defaults to 72 (configurable via SettingsManager).
Color thresholds: green <= limit, yellow <= limit+22, red > limit+22.
"""

from __future__ import annotations

import pytest

from gitmgr.views.commit_panel import CommitPanel


def test_counter_shows_character_count(qtbot):
    """Verify the counter displays the correct character count."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    panel._message_edit.setPlainText("Hello world")
    assert "11/72" in panel._char_counter.text()


def test_counter_color_green_under_limit(qtbot):
    """Counter should be green when subject is <= limit (72) chars."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    panel._message_edit.setPlainText("Short message")
    assert "#28a745" in panel._char_counter.styleSheet()


def test_counter_color_yellow_over_limit(qtbot):
    """Counter should be yellow when subject is limit+1 to limit+22 chars."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    panel._message_edit.setPlainText("x" * 80)  # 80 > 72, 80 <= 94
    assert "#e8a230" in panel._char_counter.styleSheet()


def test_counter_color_red_far_over_limit(qtbot):
    """Counter should be red when subject exceeds limit+22 chars."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    panel._message_edit.setPlainText("x" * 100)  # 100 > 94
    assert "#d73a49" in panel._char_counter.styleSheet()


def test_counter_only_counts_first_line(qtbot):
    """Counter should only reflect the first line length."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    panel._message_edit.setPlainText(
        "Short\n\nThis is a much longer body that should not affect the counter"
    )
    assert "5/72" in panel._char_counter.text()


def test_counter_starts_at_zero(qtbot):
    """Counter should show 0/72 initially."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    assert "0/72" in panel._char_counter.text()


def test_counter_boundary_at_limit(qtbot):
    """Counter at exactly 72 should be green (at limit)."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    panel._message_edit.setPlainText("x" * 72)
    assert "72/72" in panel._char_counter.text()
    assert "#28a745" in panel._char_counter.styleSheet()


def test_counter_boundary_at_warning(qtbot):
    """Counter at exactly 94 (limit+22) should be yellow."""
    panel = CommitPanel()
    qtbot.addWidget(panel)
    panel._message_edit.setPlainText("x" * 94)
    assert "94/72" in panel._char_counter.text()
    assert "#e8a230" in panel._char_counter.styleSheet()
