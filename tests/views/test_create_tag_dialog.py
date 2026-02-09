"""Tests for CreateTagDialog."""

from __future__ import annotations

import pytest

from gitmgr.views.create_tag_dialog import CreateTagDialog


def test_create_tag_dialog_creation(qtbot):
    """CreateTagDialog creates without error."""
    dialog = CreateTagDialog()
    qtbot.addWidget(dialog)
    assert dialog._name_edit is not None
    assert dialog._annotated_check is not None


def test_annotated_toggle_shows_message(qtbot):
    """Checking annotated shows message field."""
    dialog = CreateTagDialog()
    qtbot.addWidget(dialog)
    dialog.show()

    assert dialog._message_edit.isHidden()
    dialog._annotated_check.setChecked(True)
    assert not dialog._message_edit.isHidden()


def test_lightweight_hides_message(qtbot):
    """Unchecking annotated hides message field."""
    dialog = CreateTagDialog()
    qtbot.addWidget(dialog)
    dialog.show()

    dialog._annotated_check.setChecked(True)
    dialog._annotated_check.setChecked(False)
    assert dialog._message_edit.isHidden()
