"""Tests for the gitmoji picker."""

from __future__ import annotations

import pytest

from gitmgr.resources.gitmoji import GITMOJI
from gitmgr.views.gitmoji_picker import GitmojiPicker


def test_gitmoji_data_not_empty():
    """Verify GITMOJI list has entries."""
    assert len(GITMOJI) > 0
    assert len(GITMOJI) >= 40  # Should have at least 40 entries


def test_gitmoji_entries_have_three_fields():
    """Verify each entry is (str, str, str)."""
    for entry in GITMOJI:
        assert len(entry) == 3
        emoji, code, desc = entry
        assert isinstance(emoji, str)
        assert isinstance(code, str)
        assert isinstance(desc, str)
        # Verify code format
        assert code.startswith(":")
        assert code.endswith(":")
        # Verify emoji is non-empty
        assert len(emoji) > 0
        # Verify description is non-empty
        assert len(desc) > 0


def test_gitmoji_picker_creates(qtbot):
    """Create picker, verify it has buttons."""
    picker = GitmojiPicker()
    qtbot.addWidget(picker)

    # Verify window title
    assert picker.windowTitle() == "Select Gitmoji"

    # Verify search box exists
    assert picker._search is not None
    assert picker._search.placeholderText() == "Search emoji..."

    # Verify grid has buttons (one per gitmoji entry)
    assert len(picker._buttons) == len(GITMOJI)

    # Verify first button exists and has proper setup
    first_btn, emoji, code, desc = picker._buttons[0]
    assert first_btn.text() == emoji
    assert code in first_btn.toolTip()
    assert desc in first_btn.toolTip()


def test_gitmoji_picker_filter(qtbot):
    """Test search filter functionality."""
    picker = GitmojiPicker()
    qtbot.addWidget(picker)

    # Initially all buttons should not be hidden
    for btn, _, _, _ in picker._buttons:
        assert not btn.isHidden()

    # Filter by description text
    picker._search.setText("bug")
    bug_buttons = [btn for btn, _, code, desc in picker._buttons if "bug" in desc.lower() or "bug" in code.lower()]
    assert len(bug_buttons) > 0
    for btn in bug_buttons:
        assert not btn.isHidden()

    # Some buttons should be hidden
    hidden_count = sum(1 for btn, _, _, _ in picker._buttons if btn.isHidden())
    assert hidden_count > 0

    # Clear filter - all should be visible again
    picker._search.setText("")
    for btn, _, _, _ in picker._buttons:
        assert not btn.isHidden()


def test_gitmoji_picker_selection(qtbot):
    """Test emoji selection emits correct signal."""
    picker = GitmojiPicker()
    qtbot.addWidget(picker)

    # Track emitted signals
    emitted = []
    picker.emoji_selected.connect(lambda e, c: emitted.append((e, c)))

    # Click first button
    first_btn, emoji, code, desc = picker._buttons[0]
    first_btn.click()

    # Verify signal was emitted
    assert len(emitted) == 1
    assert emitted[0] == (emoji, code)
