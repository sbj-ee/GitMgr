"""Tests for the co-author dialog."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QSettings

from gitmgr.views.coauthor_dialog import CoauthorDialog


def test_coauthor_dialog_creates(qtbot):
    """Verify dialog creates with expected title and widgets."""
    dialog = CoauthorDialog()
    qtbot.addWidget(dialog)
    assert dialog.windowTitle() == "Add Co-author"
    assert dialog._name_edit is not None
    assert dialog._email_edit is not None


def test_coauthor_trailer_format(qtbot):
    """Verify signal emits correct name and email."""
    dialog = CoauthorDialog()
    qtbot.addWidget(dialog)
    emitted = []
    dialog.coauthor_selected.connect(lambda n, e: emitted.append((n, e)))
    dialog._name_edit.setText("Test User")
    dialog._email_edit.setText("test@example.com")
    dialog._add_btn.click()
    assert len(emitted) == 1
    assert emitted[0] == ("Test User", "test@example.com")


def test_coauthor_empty_fields_no_emit(qtbot):
    """Add button with empty fields should not emit signal."""
    dialog = CoauthorDialog()
    qtbot.addWidget(dialog)
    emitted = []
    dialog.coauthor_selected.connect(lambda n, e: emitted.append((n, e)))
    # Both empty
    dialog._add_btn.click()
    assert len(emitted) == 0
    # Only name
    dialog._name_edit.setText("Name")
    dialog._add_btn.click()
    assert len(emitted) == 0
    # Only email
    dialog._name_edit.clear()
    dialog._email_edit.setText("email@test.com")
    dialog._add_btn.click()
    assert len(emitted) == 0


def test_coauthor_recent_list_persistence(qtbot):
    """Verify recent co-authors are persisted across dialog instances."""
    # Clear any existing settings
    settings = QSettings()
    settings.remove("recent_coauthors")

    dialog = CoauthorDialog()
    qtbot.addWidget(dialog)
    dialog._name_edit.setText("Recent User")
    dialog._email_edit.setText("recent@example.com")
    dialog._add_btn.click()

    # Create a new dialog - should show the recent entry
    dialog2 = CoauthorDialog()
    qtbot.addWidget(dialog2)
    assert dialog2._recent_list.count() >= 1

    # Cleanup
    settings.remove("recent_coauthors")


def test_coauthor_recent_click_fills_fields(qtbot):
    """Clicking a recent co-author should fill name and email fields."""
    settings = QSettings()
    settings.remove("recent_coauthors")

    # Add a recent entry
    dialog = CoauthorDialog()
    qtbot.addWidget(dialog)
    dialog._name_edit.setText("Click User")
    dialog._email_edit.setText("click@example.com")
    dialog._add_btn.click()

    # Open new dialog and click the recent item
    dialog2 = CoauthorDialog()
    qtbot.addWidget(dialog2)
    assert dialog2._recent_list.count() >= 1
    item = dialog2._recent_list.item(0)
    dialog2._recent_list.itemClicked.emit(item)
    assert dialog2._name_edit.text() == "Click User"
    assert dialog2._email_edit.text() == "click@example.com"

    # Cleanup
    settings.remove("recent_coauthors")


def test_coauthor_recent_max_entries(qtbot):
    """Recent list should be capped at 10 entries."""
    settings = QSettings()
    settings.remove("recent_coauthors")

    # Add 12 entries
    for i in range(12):
        dialog = CoauthorDialog()
        qtbot.addWidget(dialog)
        dialog._name_edit.setText(f"User {i}")
        dialog._email_edit.setText(f"user{i}@example.com")
        dialog._add_btn.click()

    # Verify cap
    dialog_final = CoauthorDialog()
    qtbot.addWidget(dialog_final)
    assert dialog_final._recent_list.count() <= 10

    # Cleanup
    settings.remove("recent_coauthors")
